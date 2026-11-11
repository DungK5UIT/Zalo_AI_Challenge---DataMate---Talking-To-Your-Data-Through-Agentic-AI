#!/bin/bash
# Image entrypoint. The organizers' command (--entrypoint bash ... /code/predict.sh) never reaches this file; it exists so
# that every other way of starting the container works too:
#   docker run IMAGE                                  -> bash /code/predict.sh  (the image's CMD)
#   docker run IMAGE /code/predict.sh                 -> bash /code/predict.sh
#   docker run IMAGE bash /code/predict.sh            -> as typed
#   docker run -it IMAGE /bin/bash                    -> an interactive shell
# (With a bare `bash` entrypoint the last two failed: bash tried to run /bin/bash as a script, exit 126.)
[ $# -eq 0 ] && exec bash /code/predict.sh
case "$1" in
  *.sh) exec bash "$@" ;;
esac
exec "$@"
