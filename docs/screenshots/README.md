# UI screenshots to capture

Place screenshots in this folder so the main README can link to them.

1. `clean-run.png` – The web UI after a secure run with only `pass` results.
   Capture the summary line (e.g. "3 comparisons · 3 pass · 0 potential IDOR")
   and one expanded result card showing the owner and other responses.

2. `findings-run.png` – The web UI after a vulnerable run with at least one
   `potential_idor` result. Capture the summary line and one expanded card
   showing the status codes and redacted response bodies.

Both images should show the base URL input, the accounts list, and the results
section so a reader can see the full workflow at a glance.
