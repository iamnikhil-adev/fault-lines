# Labelling: how to use the tool

Rules are in [labelling-guide.md](labelling-guide.md). This page is the 2-minute version.

## Start

```powershell
wsl -d Ubuntu --cd C:\Users\Nikhil\Desktop\Projects\FaultLines -- make label QUEUE=g2
```

Open <http://127.0.0.1:8321>. The page is local only. Your labels are saved the moment you press
Enter. You can stop at any time and continue later; finished items do not come back.

## What you see

1. The **update text** and the service that posted it (read only this; do not look anything up).
2. A box to type the **provider**, with a clickable list below it that filters as you type.
   Buttons: **None**, **Unknown outside party**, **Unclear**, and **Skip for now**.
3. A box for the **stated start time** (UTC, `YYYY-MM-DD HH:MM`); leave it empty unless the text
   states a start.

Keys: type then **Enter** saves; **Alt+N** none; **Alt+U** unknown; **Alt+C** unclear;
**Alt+S** skip.

## Three examples

All made up.

| Update text (poster: Acme Mail) | Provider | Start time |
|---|---|---|
| "Since 14:05 UTC, message sending fails because AWS is reporting problems in us-east-1." | Amazon Web Services | date of the update, 14:05 |
| "Slack notifications from Acme are delayed. We are working on a fix." | None (Slack is what broke, not the stated cause) | empty |
| "Delivery is delayed because of an issue at our email vendor." | Unknown outside party | empty |

If you are unsure after reading the rules, choose **Unclear** rather than guessing.
