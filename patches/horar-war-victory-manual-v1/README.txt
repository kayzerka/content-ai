Horar: WAR_VICTORY geometry / manual calculation fix V1
Based on the exact local diagnostic archive from 28 December 2026.
The patch is guarded by original SHA256 fingerprints. If anything changed, stop.
No git operations, no database writes, no CRM changes, no automatic restart.
On Mac run from unpacked folder:
  /Volumes/B/Regresolog/content_ai/venv/bin/python -B install_horar_fix.py
Native tests use the pinned Horar Modern V5 installed on the Mac; rollback on failure.
Recognizes explicit two known named state questions about winning a war.
Project symbolism: question subject H1, opponent H7, respective success H10/H4.
No final victory prediction or date is certified; chart and role geometry only.
Manual charts preserve operator selection. Explicit manual mode accepts valid house fields on Calculate.
Unknown country labels/ambiguous phrasing remain available for manual selection.
