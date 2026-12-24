
---
How the lines reach me. Only for you, not a part of the answer:

- If you cannot run commands on my computer, write them here in the chat. I paste them back.
- If you can, write them into a text file and send that. Then I need not paste anything:

  curl -s -H "X-Underlight: 1" --data-binary "@answer.txt" "{address}/underlight/do/take_answer?ask={ask}"

  In PowerShell the command is called curl.exe. `"ok": true` means that it has arrived.
- If a command that you leave running in the background wakes you when it ends, start this one afterwards. It ends with my next wish:

  curl -sN -H "X-Underlight: 1" "{address}/underlight/listen?chat={chat}&who=YOUR-NAME"
