"""
client.py — Bidder client for the real-time bidding system.

Connects to the server, registers a username, and places bids.
Uses only Python standard library: socket and threading.
"""

import socket
import threading
import sys


def connect(host, port):
    """Create TCP socket and connect to server (no role identifier sent)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    return sock


def receive_loop(sock, stop_event):
    """Read lines from socket and print to stdout; exit on disconnect or error."""
    try:
        with sock.makefile('r') as infile:
            for line in infile:
                msg = line.rstrip()
                # Pretty-print server messages
                if msg.startswith("WELCOME|"):
                    pass  # handled in send_loop
                elif msg.startswith("USERNAME_OK|"):
                    name = msg.split("|", 1)[1]
                    print(f"\n✓ Registered as '{name}'. Waiting for auction...")
                elif msg.startswith("USERNAME_TAKEN|"):
                    name = msg.split("|", 1)[1]
                    print(f"\n✗ Username '{name}' is taken. Try another.")
                elif msg.startswith("AUCTION_START|"):
                    parts = msg.split("|")
                    print(f"\n🔔 Auction started! Item: {parts[1]}  |  Minimum bid: {parts[2]}")
                    print("Enter a number to place a bid (or 'quit' to exit):")
                elif msg.startswith("BID_UPDATE|"):
                    parts = msg.split("|")
                    print(f"\n📈 New highest bid: {parts[1]} by {parts[2]}")
                elif msg.startswith("BID_REJECTED|"):
                    reason = msg.split("|", 1)[1]
                    print(f"\n✗ Bid rejected: {reason}")
                elif msg.startswith("AUCTION_END|WINNER|"):
                    parts = msg.split("|")
                    print(f"\n🏆 Auction ended! Winner: {parts[2]} with a bid of {parts[3]}")
                elif msg == "AUCTION_END|NO_WINNER":
                    print("\n🏁 Auction ended with no winner.")
                elif msg == "NO_AUCTION":
                    print("\n⏳ No auction is currently running. Waiting...")
                elif msg.startswith("ERROR|"):
                    err = msg.split("|", 1)[1]
                    print(f"\n⚠ Error: {err}")
                else:
                    print(f"\n[SERVER] {msg}")
    except OSError:
        pass
    finally:
        stop_event.set()


def send_loop(sock, stop_event):
    """Interactive prompt — register username then place bids."""
    print("=== Bidder Console ===")
    print("Connecting to server...")

    # Wait for WELCOME from server, then send username
    sock.settimeout(5.0)
    try:
        buf = b""
        while b"\n" not in buf:
            chunk = sock.recv(1024)
            if not chunk:
                print("Server disconnected.")
                return
            buf += chunk
        sock.settimeout(None)
    except socket.timeout:
        sock.settimeout(None)

    # Register username
    while not stop_event.is_set():
        try:
            username = input("Enter your username: ").strip()
        except EOFError:
            return
        if not username:
            print("Username cannot be empty.")
            continue
        try:
            sock.sendall(f"USERNAME|{username}\n".encode("utf-8"))
        except OSError:
            print("Connection lost.")
            return
        break

    print("Type a number to place a bid, or 'quit' to exit.\n")

    # Bidding loop
    while not stop_event.is_set():
        try:
            entry = input("").strip()
        except EOFError:
            break

        if entry.lower() == "quit":
            break

        if not entry:
            continue

        try:
            float(entry)  # validate it's a number
            sock.sendall(f"BID|{entry}\n".encode("utf-8"))
        except ValueError:
            print("  Invalid amount — enter a number.")
        except OSError:
            print("  Connection lost.")
            break


if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 9999

    try:
        sock = connect(host, port)
    except ConnectionRefusedError:
        print(f"Could not connect to server at {host}:{port}. Is the server running?")
        sys.exit(1)

    stop_event = threading.Event()
    receive_thread = threading.Thread(target=receive_loop, args=(sock, stop_event), daemon=True)
    receive_thread.start()

    send_loop(sock, stop_event)
    sock.close()
