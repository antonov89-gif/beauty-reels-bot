"""Scoped keeper change: an armed host handoff fails closed on controller loss.

No RPC changes, new lock or supervisor. A confirmed cancellation before any API
stop request uses the original authenticated recovery. A real host stop removes
the volatile rules. Unexpected residual rules require forensic review, not flush.
"""
from pathlib import Path
import sys
def patch(path):
    path=Path(path);text=path.read_text()
    before='    def recover():\n        def drop():\n'
    after='''    def recover():
        # Owner-approved host shutdown is a distributed handoff, not a binary
        # transaction. Once armed, EOF must not reopen admission in the gap
        # between the Actions readiness read and the Codespaces stop request.
        handoff = json.loads((folder / "journal.json").read_text())
        if handoff.get("host_handoff") is True:
            if (handoff.get("operation") != "authorized-single-host-cycle"
                    or handoff["original"] != handoff["intended"]):
                return False
            if not handoff.get("host_cancelled") and not handoff.get("committed"):
                return False  # Preserve fence; never resume admission on ambiguity.
        def drop():
'''
    if text.count(before)!=1:raise ValueError('Reviewed keeper anchor differs')
    text=text.replace(before,after);compile(text,str(path),'exec');path.write_text(text)
if __name__=='__main__':patch(sys.argv[1])
