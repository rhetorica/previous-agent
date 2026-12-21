/*
  Previous - agent.h  (sidestep capture patch)
  This file is distributed under the GNU General Public License, version 2
  or at your option any later version. Read the file gpl.txt for details.
*/
#ifndef PREV_AGENT_H
#define PREV_AGENT_H
#ifdef __cplusplus
extern "C" {
#endif
#include <stdbool.h>
bool Agent_Command(const char *line);
void Agent_Tick(void);
#ifdef __cplusplus
}
#endif
#endif
