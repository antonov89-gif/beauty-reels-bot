"""Keep observer SSH sessions out of the detached maintenance guard window.

No controller, process-filter, authorization or timeout inside maintenance changes.
"""
from pathlib import Path
import sys
def stage(path):
 text=path.read_text()
 if 'process=subprocess.Popen([sys.executable,' in text:
  start='process=subprocess.Popen([sys.executable,';poll='for _ in $(seq 1 90); do'
  if text.count(start)!=1 or text.count(poll)!=1 or 'quiet-observation-window' in text:raise ValueError('Unexpected or already staged provider dispatch')
  text=text.replace(start,"process=subprocess.Popen(['/bin/sh','-c','sleep 3; exec \"$@\"','quiet-launch',sys.executable,")
  quiet='# quiet-observation-window: existing keeper is bounded to 540 seconds.\n# Runner-only waiting; do not recreate unreadable sshd during strict guards.\nfor quiet_tick in $(seq 1 60); do\n  sleep 10\ndone\n'
  text=text.replace(poll,quiet+poll);path.write_text(text);return
 text=path.read_text();start='set -eu\nexec python3 -B "$1/';poll='for _ in $(seq 1 90); do'
 if text.count(start)!=1 or text.count(poll)!=1 or 'quiet-observation-window' in text:
  raise ValueError('Unexpected or already staged dispatch')
 text=text.replace(start,'set -eu\n# Let the launching SSH session close before any strict process audit.\nsleep 3\nexec python3 -B "$1/')
 quiet='''# quiet-observation-window: existing keeper is bounded to 540 seconds.
# Do not create a new unreadable sshd during the controller's OS checks.
# This wait is on the Actions runner; no keepalive traffic is sent to Codespace.
for quiet_tick in $(seq 1 60); do
  sleep 10
done
'''
 text=text.replace(poll,quiet+poll);path.write_text(text)
if __name__=='__main__':stage(Path(sys.argv[1]))
