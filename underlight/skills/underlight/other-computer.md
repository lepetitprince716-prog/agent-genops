# When the graphics card is in another computer

Skip this page if the person has one computer. It is only for somebody who talks to you on a laptop while the pictures are drawn on another machine at home.

Three ways, the easiest first:

- **Work on the computer with the card.** Run your program there and look at that screen from the laptop with whatever remote desktop the person uses. Nothing has to be set up in the desk.
- **Use only its page.** ComfyUI on that computer has to be started with `--listen`; then the page opens on any device at home under `http://<name of that computer>:8188/underlight/`. With "Copy for my AI" you write, and the page draws.
- **Bring the tools to you.** The desk talks to a program through its standard input and output, so `ssh` can carry it. In your program's settings the command is `ssh`, and what follows is the user and name of that computer, then the same command that the desk's own entry has there: its Python, `cli.py`, `mcp`. Signing in must work without a password being asked.

What is different then:

- `open_desk` opens the browser on the other computer. Give the person the address for their own instead.
- `save_as` saves over there. Files and folders you read about are on that computer.
- Models are fetched over there too. Never carry them through the laptop.

With `--listen` everybody in the same network can use this ComfyUI, without a password. That is for a network at home. Do not open the port to the internet, and do not help with it; for the way from outside there are private networks that both computers join.

You need the name of the other computer from the person. Do not search the network for it.
