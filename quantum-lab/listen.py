"""Eve listens to the two lines inside the bank: front door to app, and app to database.

Run it from the repository root while the bank is running, and stop it with Ctrl+C:
    docker compose run --rm eve

Eve has found a way into the bank's inner network. She only listens and changes nothing,
so nobody notices her. This demo works only on our own containers.
"""

import re
import socket
from collections import defaultdict

EVERY_PACKET = 3  # the kernel's number for "all packets, coming in and going out"
IPV4, TCP = 0x0800, 6

# Each line ends at a numbered door, called a port. Who calls there, and who answers?
LINES = {8000: ("front door", "app"), 5432: ("app", "database")}

# What Eve hopes to find. Her screen shows it in yellow.
WANTED = re.compile(r"username=|password=|__Host-session=|Sara Demo|Omar Demo|QSB-\d{4}|\$argon2id\$")
# Health checks and the stylesheet are of no use to her.
SMALL_TALK = re.compile(rb"GET /(health|static/)|SELECT 1\0")
# A locked conversation opens with a greeting that isn't locked yet. In it, the server names the
# key exchange, so Eve knows which lock she'd have to break. These are the bytes she looks for.
LOCKS = {
    b"\x00\x33\x00\x24\x00\x1d": "X25519. A quantum computer may open it one day, so she keeps the recording.",
    b"\x00\x33\x00\x45\x00\x17": "P-256. A quantum computer may open it one day, so she keeps the recording.",
    b"\x00\x33\x04\x64\x11\xec": "X25519MLKEM768. No known attack opens it, not even with a quantum computer.",
}


def open_packet(packet: bytes) -> tuple[int, int, bytes]:
    """A packet is a message in two envelopes: IP says which computer, and TCP says which door.

    Returns the sender's door, the receiver's door, and the message.
    """
    tcp = packet[4 * (packet[0] & 15) :]
    message = tcp[4 * (tcp[12] >> 4) :]
    return int.from_bytes(tcp[0:2]), int.from_bytes(tcp[2:4]), message


def as_text(message: bytes) -> str:
    """The message on Eve's screen: anything that isn't a letter, a digit or a sign becomes a dot."""
    text = message.decode("latin-1")
    # Eve reads these two in full. We hide them, so that a screenshot never gives them away.
    text = re.sub(r"password=[^&]*", "password=(Eve reads it, this screen hides it)", text)
    text = re.sub(r"(__Host-session=[\w.-]{40})[\w.-]*", r"\1(and so on)", text)
    return re.sub(r"([^ -~]| {2,})+", ".", text)


def show(line: tuple[str, str], conversation: list[tuple[str, bytes]]) -> None:
    """Print each message in which Eve finds something, or else a sample of what she gets."""
    messages = [(way, as_text(message)) for way, message in conversation]
    finds = [(way, text) for way, text in messages if WANTED.search(text) and "GET /static/" not in text]
    for way, text in finds:
        start = max(0, WANTED.search(text).start() - 20)
        print(f"\n{way}\n   " + WANTED.sub("\033[1;33m\\g<0>\033[0m", text[start : start + 300]))

    everything = b"".join(message for _, message in conversation)
    if not finds and not SMALL_TALK.search(everything):
        longest = max((text for _, text in messages), key=len)
        print(f"\n{line[0]} -> {line[1]}: {len(everything):,} bytes, and nothing she can use")
        print("   " + longest[:120])
        for greeting, lock in LOCKS.items():
            if greeting in everything:
                print(f"   The lock: {lock}")


def main() -> None:
    # This kind of socket gets a copy of every packet that passes the app's network card.
    card = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(EVERY_PACKET))
    card.settimeout(0.5)
    print("Eve is listening inside the bank. Press Ctrl+C to stop.")

    conversations = defaultdict(list)
    while True:
        try:
            packet, (card_name, kind, *_) = card.recvfrom(65535)
        except TimeoutError:  # half a second of silence: time to show what she heard
            for (port, _), conversation in conversations.items():
                show(LINES[port], conversation)
            conversations.clear()
            continue
        if card_name == "lo" or kind != IPV4 or packet[9] != TCP:
            continue  # the app talking to itself, or something else than TCP
        sender, receiver, message = open_packet(packet)
        if message and receiver in LINES:  # a question
            caller, owner = LINES[receiver]
            conversations[receiver, sender].append((f"{caller} -> {owner}", message))
        elif message and sender in LINES:  # an answer
            caller, owner = LINES[sender]
            conversations[sender, receiver].append((f"{owner} -> {caller}", message))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nEve stops listening.")
