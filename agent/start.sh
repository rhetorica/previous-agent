#!/bin/sh
# Start the patched Previous headless, using upstream's headless mode
# (SDL dummy drivers + --dialogs off) and control FIFO.
#   start.sh PREVIOUS_BINARY CONFIG RUNDIR [more previous options]
# Agent commands go to RUNDIR/control as "previous-agent <cmd>" lines
# (agentctl.py does this); replies land in RUNDIR/out.log, the log in
# RUNDIR/err.log, and DMA messages in RUNDIR/dma.log (PREVIOUS_DMA_LOG).
BIN=${1:?previous binary}; CFG=${2:?config file}; RUN=${3:?run dir}; shift 3
mkdir -p "$RUN" && cd "$RUN" && rm -f control && : > out.log
PREVIOUS_DMA_LOG=${PREVIOUS_DMA_LOG:-$RUN/dma.log} \
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy nohup "$BIN" --dialogs off \
  -c "$CFG" --sound off --cmd-fifo "$RUN/control" "$@" > out.log 2> err.log &
echo "previous started, pid $!"
