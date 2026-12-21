/*
  Previous - agent.c  (sidestep capture patch)

  This file is distributed under the GNU General Public License, version 2
  or at your option any later version. Read the file gpl.txt for details.

  Scripted input and capture commands for driving the emulated machine
  without a GUI.  They arrive through Previous' own control channel
  (--cmd-fifo or --control-socket, see remote.howto.txt) as
      previous-agent <command>
  and replies go to stdout, one line each, prefixed "ok", "err" or "t=".
  The control channel is read 4 times a second; commands are queued and the
  queue runs on every emulator tick, so timing within a batch is exact.

  Every command runs on the emulator thread from Main_EventHandler (200 Hz of
  emulated time), so input and grabs are synchronous with the guest.  Times
  are emulated microseconds (Timing_GetTime); run with realtime off.

  Commands (one per line; a line starting with '#' is a comment):
    move DX DY          relative mouse motion, sent in chunks (see chunk)
    home                slam the pointer into the top-left corner
    moveto X Y          home, settle 100 ms, then move 1:1 to (X, Y);
                        with the tablet attached, one absolute pen move
    chunk N             max counts per mouse packet (default 1)
    pace N              ticks (5 ms) between input packets (default 2);
                        with chunk 1 and pace >= 2 the guest moves 1:1
    down [right]        mouse button down (left unless "right")
    up [right]          mouse button up
    click [right]       down, one tick, up
    keydown NAME [MODS...]  press / release separately (hold a modifier:
    keyup NAME [MODS...]    keydown Left_GUI ... keyup Left_GUI)
    key NAME [MODS...]  press+release an SDL key name (a, Return, Up...),
                        MODS from shift ctrl alt cmd
    type TEXT           type printable ASCII text
    wait MS             let MS milliseconds of emulated time pass
    grab PATH [SLOT]    write a PNG of the screen (slot -1 = group, default:
                        slot 0, or the first NeXTdimension if enabled)
    record DIR [SLOT]   from now on, write DIR/<usec>.png whenever the frame
                        changes (checked every tick)
    stoprecord
    time                print emulated time in microseconds
    echo TEXT           print TEXT (use as a sync marker)
    quit                stop the emulator
*/
const char Agent_fileid[] = "Previous agent.c";

#include "main.h"
#include "configuration.h"
#include "kms.h"
#include "grab.h"
#include "dimension.hpp"
#include "agent.h"
#include "gui-sdl/sdlkeymap.h"
#include "tablet.h"
#include "screen.h"

#include <SDL3/SDL.h>
#include <ctype.h>
#include <stdarg.h>
#include <strings.h>

extern uint64_t Timing_GetTime(void);

#define LINE_MAX_LEN 1024
#define MOVETO_SETTLE 20   /* ticks (100 ms) after a tablet moveto */
#define QUEUE_MAX    65536  /* a moveto queues X+Y packets; a batch can hold many */

/* A queue of primitive actions, consumed at most one input packet per tick
 * so the guest sees each packet. */
typedef enum { A_MOVETO, A_MOVE, A_BUTTON, A_KEY, A_WAIT_UNTIL, A_LINE } atype;
typedef struct {
	atype type;
	int a, b, c;
	uint64_t t;
	char *line;
} action;

static action queue[QUEUE_MAX];
static int qhead = 0, qtail = 0;
static int chunk = 1;
static int pace = 2;          /* ticks (5 ms) between input packets */
static int sinceInput = 1000;
static bool recording = false;
static char recdir[LINE_MAX_LEN];
static int recslot = 0;
static uint64_t lasthash = 0;
static bool waiting = false;
static uint64_t waitUntil = 0;

static void reply(const char *fmt, ...) {
	va_list ap;
	va_start(ap, fmt);
	vfprintf(stdout, fmt, ap);
	va_end(ap);
	fputc('\n', stdout);
	fflush(stdout);
}

static int default_slot(void) {
	int i;
	for (i = 0; i < ND_MAX_BOARDS; i++) {
		if (ConfigureParams.Dimension.board[i].bEnabled) return ND_SLOT(i);
	}
	return 0;
}

static bool queuefull = false;   /* reported once per overflow */

static bool push(action a) {
	int next = (qtail + 1) % QUEUE_MAX;
	if (next == qhead) {
		if (!queuefull) {
			queuefull = true;
			fprintf(stdout, "err queue full: input dropped\n");
			fflush(stdout);
		}
		return false;
	}
	queuefull = false;
	queue[qtail] = a;
	qtail = next;
	return true;
}

static void push_move(int dx, int dy) {
	while (dx || dy) {
		int sx = dx > chunk ? chunk : (dx < -chunk ? -chunk : dx);
		int sy = dy > chunk ? chunk : (dy < -chunk ? -chunk : dy);
		if (chunk == 1 && sx && sy) {
			/* the guest scales any packet whose |dx|+|dy| > 1, so a 1:1
			 * diagonal step goes out as two single-axis packets */
			action ax = { A_MOVE, sx, 0, 0, 0, NULL };
			action ay = { A_MOVE, 0, sy, 0, 0, NULL };
			push(ax); push(ay);
		} else {
			action a = { A_MOVE, sx, sy, 0, 0, NULL };
			push(a);
		}
		dx -= sx; dy -= sy;
	}
}

/* moveto and home queue an A_MOVETO marker followed by the relative packets
 * that do the job with a plain mouse.  If the guest has attached the tablet
 * by the time the marker runs, the pen is put on (X, Y) in one absolute event
 * and the relative packets are skipped: once bTabletEnabled is set, Previous
 * sends button presses to the tablet, so the pointer has to be moved there
 * too or clicks land at the pen's last position. */
static int push_moveto(int x, int y) {
	action a = { A_MOVETO, x, y, 0, 0, NULL };
	int at = qtail;
	push(a);
	return at;
}

static void finish_moveto(int at) {
	queue[at].c = (qtail - at - 1 + QUEUE_MAX) % QUEUE_MAX;
}

static bool tablet_active(void) {
	return ConfigureParams.Tablet.nTabletType && bTabletEnabled;
}

/* where the harness has put the pointer; exact after moveto/home, and kept
 * up to date by every move (1:1 with the default chunk and pace) */
static int ptrx = 0, ptry = 0;

static int clampi(int v, int lo, int hi) {
	return v < lo ? lo : (v > hi ? hi : v);
}

/* the same event sdlevent.c hands to Keymap_MouseMove for a host mouse
 * (absolute position in screen pixels, plus the relative motion) */
static void pen_to(int x, int y) {
	SDL_MouseMotionEvent ev;
	x = clampi(x, 0, screen_w - 1);
	y = clampi(y, 0, screen_h - 1);
	memset(&ev, 0, sizeof(ev));
	ev.x = (float)x;
	ev.y = (float)y;
	ev.xrel = (float)(x - ptrx);
	ev.yrel = (float)(y - ptry);
	ptrx = x;
	ptry = y;
	Keymap_MouseMove(&ev);
}

static int parse_int(const char *s) {
	return (int)strtol(s, NULL, 0);
}

/* Previous takes the modifier state from each key event (as SDL reports it),
 * so a held modifier is remembered here and added to every later event. */
static int heldmods = 0;

static int modbit(SDL_Keycode k) {
	switch (k) {
	case SDLK_LSHIFT: return SDL_KMOD_LSHIFT;
	case SDLK_RSHIFT: return SDL_KMOD_RSHIFT;
	case SDLK_LCTRL:  return SDL_KMOD_LCTRL;
	case SDLK_RCTRL:  return SDL_KMOD_RCTRL;
	case SDLK_LALT:   return SDL_KMOD_LALT;
	case SDLK_RALT:   return SDL_KMOD_RALT;
	case SDLK_LGUI:   return SDL_KMOD_LGUI;
	case SDLK_RGUI:   return SDL_KMOD_RGUI;
	default:          return 0;
	}
}

static int parse_mods(char **tok, int n) {
	int i, m = 0;
	for (i = 0; i < n; i++) {
		if (!strcasecmp(tok[i], "shift")) m |= SDL_KMOD_LSHIFT;
		else if (!strcasecmp(tok[i], "ctrl")) m |= SDL_KMOD_LCTRL;
		else if (!strcasecmp(tok[i], "alt")) m |= SDL_KMOD_LALT;
		else if (!strcasecmp(tok[i], "cmd")) m |= SDL_KMOD_LGUI;
	}
	return m;
}

/* Modifiers are sent as real key presses, the way SDL reports a keyboard:
 * the modifier key goes down, the key goes down and up, the modifier key
 * comes up.  Each event's modifier state then comes from heldmods alone, so
 * nothing stays "held" in the guest after a shifted character or a Cmd-key
 * (which would turn the next click into a shift- or Cmd-click). */
static const struct { int bit; SDL_Keycode key; } modkeys[] = {
	{ SDL_KMOD_LCTRL,  SDLK_LCTRL },
	{ SDL_KMOD_LALT,   SDLK_LALT },
	{ SDL_KMOD_LGUI,   SDLK_LGUI },
	{ SDL_KMOD_LSHIFT, SDLK_LSHIFT },
};
#define NUM_MODKEYS ((int)(sizeof(modkeys) / sizeof(modkeys[0])))

/* modifiers held at the end of what has been queued so far (keydown
 * Left_GUI ... keyup Left_GUI), so "key q cmd" inside such a hold
 * neither presses nor releases Cmd again */
static int queuedmods = 0;

static void push_modkey(SDL_Keycode key, bool down) {
	action a = { A_KEY, (int)key, 0, down, 0, NULL };
	push(a);
	if (down) queuedmods |= modbit(key);
	else queuedmods &= ~modbit(key);
}

/* press the modifiers in mods that aren't already held; returns them */
static int push_mods_down(int mods) {
	int i, pressed = 0;
	for (i = 0; i < NUM_MODKEYS; i++) {
		if ((mods & modkeys[i].bit) && !(queuedmods & modkeys[i].bit)) {
			push_modkey(modkeys[i].key, true);
			pressed |= modkeys[i].bit;
		}
	}
	return pressed;
}

static void push_mods_up(int mods) {
	int i;
	for (i = NUM_MODKEYS - 1; i >= 0; i--) {
		if (mods & modkeys[i].bit) push_modkey(modkeys[i].key, false);
	}
}

static void push_key(int sdlkey, bool down) {
	if (modbit((SDL_Keycode)sdlkey)) {
		push_modkey((SDL_Keycode)sdlkey, down);
	} else {
		action a = { A_KEY, sdlkey, 0, down, 0, NULL };
		push(a);
	}
}

static void push_sdlkey(int sdlkey, int sdlmod) {
	int pressed = push_mods_down(sdlmod);
	push_key(sdlkey, true);
	push_key(sdlkey, false);
	push_mods_up(pressed);
}

static void push_char(char ch) {
	static const char *shifted = "~!@#$%^&*()_+{}|:\"<>?";
	static const char *plain   = "`1234567890-=[]\\;',./";
	int mod = 0;
	int key;
	const char *p;
	if (isupper((unsigned char)ch)) { mod = SDL_KMOD_LSHIFT; ch = (char)tolower((unsigned char)ch); }
	else if ((p = strchr(shifted, ch)) && ch) { mod = SDL_KMOD_LSHIFT; ch = plain[p - shifted]; }
	key = (unsigned char)ch;
	push_sdlkey(key, mod);
}

/* Commands that must happen in order with input are queued as A_LINE and
 * executed when they reach the head of the queue. */
static void exec_line(char *line) {
	char *tok[16];
	int n = 0;
	char *save = NULL, *p;
	char copy[LINE_MAX_LEN];

	strncpy(copy, line, sizeof(copy) - 1);
	copy[sizeof(copy) - 1] = 0;
	for (p = strtok_r(copy, " \t\r\n", &save); p && n < 16; p = strtok_r(NULL, " \t\r\n", &save)) {
		tok[n++] = p;
	}
	if (n == 0) return;

	if (!strcmp(tok[0], "grab") && n >= 2) {
		int slot = n >= 3 ? parse_int(tok[2]) : default_slot();
		bool ok = Grab_ScreenToPath(slot, tok[1]);
		reply("%s grab %s t=%llu", ok ? "ok" : "err", tok[1], (unsigned long long)Timing_GetTime());
	} else if (!strcmp(tok[0], "record") && n >= 2) {
		strncpy(recdir, tok[1], sizeof(recdir) - 1);
		recslot = n >= 3 ? parse_int(tok[2]) : default_slot();
		lasthash = 0;
		recording = true;
		reply("ok record %s t=%llu", recdir, (unsigned long long)Timing_GetTime());
	} else if (!strcmp(tok[0], "stoprecord")) {
		recording = false;
		reply("ok stoprecord t=%llu", (unsigned long long)Timing_GetTime());
	} else if (!strcmp(tok[0], "time")) {
		reply("t=%llu", (unsigned long long)Timing_GetTime());
	} else if (!strcmp(tok[0], "echo")) {
		const char *rest = line + 4;
		while (*rest == ' ') rest++;
		reply("%s", rest);
	} else if (!strcmp(tok[0], "quit")) {
		reply("ok quit");
		Main_RequestQuit(false, QUIT_OK);
	} else {
		reply("err unknown: %s", tok[0]);
	}
}

static void parse_command(char *line) {
	char *tok[16];
	int n = 0;
	char *save = NULL, *p;
	char copy[LINE_MAX_LEN];

	/* '#' starts a comment only at the start of a line, so that
	 * "type #include <stdio.h>" types the '#' */
	for (p = line; *p == ' ' || *p == '\t'; p++) ;
	if (*p == '#') return;
	strncpy(copy, line, sizeof(copy) - 1);
	copy[sizeof(copy) - 1] = 0;
	for (p = strtok_r(copy, " \t\r\n", &save); p && n < 16; p = strtok_r(NULL, " \t\r\n", &save)) {
		tok[n++] = p;
	}
	if (n == 0) return;

	if (!strcmp(tok[0], "move") && n >= 3) {
		push_move(parse_int(tok[1]), parse_int(tok[2]));
	} else if (!strcmp(tok[0], "moveto") && n >= 3) {
		int saved = chunk, at;
		action w = { A_WAIT_UNTIL, 100, 0, 0, 0, NULL };
		at = push_moveto(parse_int(tok[1]), parse_int(tok[2]));
		chunk = 63;
		push_move(-4000, -4000);
		push(w);
		chunk = 1;
		push_move(parse_int(tok[1]), parse_int(tok[2]));
		chunk = saved;
		finish_moveto(at);
	} else if (!strcmp(tok[0], "home")) {
		int saved = chunk, at;
		at = push_moveto(0, 0);
		chunk = 63;
		push_move(-4000, -4000);
		chunk = saved;
		finish_moveto(at);
	} else if (!strcmp(tok[0], "pace") && n >= 2) {
		pace = parse_int(tok[1]);
		if (pace < 1) pace = 1;
		reply("ok pace %d", pace);
	} else if (!strcmp(tok[0], "chunk") && n >= 2) {
		chunk = parse_int(tok[1]);
		if (chunk < 1) chunk = 1;
		if (chunk > 63) chunk = 63;
		reply("ok chunk %d", chunk);
	} else if (!strcmp(tok[0], "down") || !strcmp(tok[0], "up") || !strcmp(tok[0], "click")) {
		bool left = !(n >= 2 && !strcmp(tok[1], "right"));
		if (strcmp(tok[0], "up")) { action a = { A_BUTTON, left, 1, 0, 0, NULL }; push(a); }
		if (strcmp(tok[0], "down")) { action a = { A_BUTTON, left, 0, 0, 0, NULL }; push(a); }
	} else if (!strcmp(tok[0], "key") || !strcmp(tok[0], "keydown") || !strcmp(tok[0], "keyup")) {
		char name[64];
		SDL_Keycode k;
		char *q;
		if (n < 2) { reply("err %s needs a key name", tok[0]); return; }
		strncpy(name, tok[1], sizeof(name) - 1);
		name[sizeof(name) - 1] = 0;
		for (q = name; *q; q++) if (*q == '_') *q = ' ';   /* Left_GUI -> "Left GUI" */
		k = SDL_GetKeyFromName(name);
		if (k == SDLK_UNKNOWN) { reply("err unknown key %s", tok[1]); return; }
		if (!strcmp(tok[0], "key")) {
			push_sdlkey((int)k, parse_mods(&tok[2], n - 2));
		} else if (!strcmp(tok[0], "keydown")) {
			push_mods_down(parse_mods(&tok[2], n - 2));
			push_key((int)k, true);
		} else {
			push_key((int)k, false);
			push_mods_up(parse_mods(&tok[2], n - 2) & queuedmods);
		}
	} else if (!strcmp(tok[0], "type")) {
		const char *s = strstr(line, "type") + 4;
		if (*s == ' ') s++;
		for (; *s && *s != '\n' && *s != '\r'; s++) push_char(*s);
	} else if (!strcmp(tok[0], "wait") && n >= 2) {
		action a = { A_WAIT_UNTIL, parse_int(tok[1]), 0, 0, 0, NULL };
		push(a);
	} else {
		action a = { A_LINE, 0, 0, 0, 0, strdup(line) };
		push(a);
	}
}

/* Run queued actions.  Input packets: one per tick.  Lines and waits are
 * processed as soon as they reach the head. */
static void run_queue(void) {
	uint64_t now = Timing_GetTime();
	bool sentInput = false;

	sinceInput++;
	while (qhead != qtail) {
		action *a = &queue[qhead];
		if (waiting) {
			if (now < waitUntil) return;
			waiting = false;
			qhead = (qhead + 1) % QUEUE_MAX;
			continue;
		}
		switch (a->type) {
		case A_WAIT_UNTIL:
			waiting = true;
			waitUntil = now + (uint64_t)a->a * 1000ULL;
			return;
		case A_LINE:
			exec_line(a->line);
			free(a->line);
			break;
		case A_MOVETO:
			if (tablet_active()) {
				if (sentInput || sinceInput < pace) return;
				pen_to(a->a, a->b);
				/* settle 100 ms, as the mouse moveto does: a press sent
				 * right after a long pen jump was seen to land at the old
				 * position */
				sentInput = true; sinceInput = pace - MOVETO_SETTLE;
				/* drop the relative packets queued behind the marker */
				qhead = (qhead + a->c) % QUEUE_MAX;
			}
			break;
		case A_MOVE:
			if (sentInput || sinceInput < pace) return;
			if (tablet_active()) {
				pen_to(ptrx + a->a, ptry + a->b);
			} else {
				kms_mouse_move(a->a, a->b);
				ptrx = clampi(ptrx + a->a, 0, screen_w - 1);
				ptry = clampi(ptry + a->b, 0, screen_h - 1);
			}
			sentInput = true; sinceInput = 0;
			break;
		case A_BUTTON:
			if (sentInput || sinceInput < pace) return;
			if (a->b) Keymap_MouseDown(a->a);
			else Keymap_MouseUp(a->a);
			sentInput = true; sinceInput = 0;
			break;
		case A_KEY:
			if (sentInput || sinceInput < pace) return;
			{
				/* same path as a real key press (KMS or ADB keyboard) */
				SDL_KeyboardEvent ev;
				memset(&ev, 0, sizeof(ev));
				ev.key = (SDL_Keycode)a->a;
				ev.scancode = SDL_GetScancodeFromKey(ev.key, NULL);
				if (a->c) heldmods |= modbit(ev.key);
				else heldmods &= ~modbit(ev.key);
				ev.mod = (SDL_Keymod)(a->b | heldmods);
				if (a->c) Keymap_KeyDown(&ev);
				else Keymap_KeyUp(&ev);
			}
			sentInput = true; sinceInput = 0;
			break;
		}
		qhead = (qhead + 1) % QUEUE_MAX;
	}
}

static void record_tick(void) {
	uint64_t h;
	char path[LINE_MAX_LEN + 32];
	if (!recording) return;
	h = Grab_ScreenHash(recslot);
	if (h != lasthash) {
		lasthash = h;
		snprintf(path, sizeof(path), "%s/%012llu.png", recdir, (unsigned long long)Timing_GetTime());
		Grab_ScreenToPath(recslot, path);
	}
}

bool Agent_Command(const char *line) {
	char buf[LINE_MAX_LEN];
	strncpy(buf, line, sizeof(buf) - 1);
	buf[sizeof(buf) - 1] = 0;
	parse_command(buf);
	return true;
}

void Agent_Tick(void) {
	run_queue();
	record_tick();
}
