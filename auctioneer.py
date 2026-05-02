"""
auctioneer.py — Privileged auctioneer client for the real-time bidding system.

Connects to the server, submits items for auction, and controls auction lifecycle.
Uses only Python standard library: socket and threading.
"""

import socket
import threading
import sys


def connect(host, port):
    """Create TCP socket, connect to server, send role identifier, return socket."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    sock.sendall(b"ROLE|AUCTIONEER\n")
    return sock


def receive_loop(sock, stop_event):
    """Read lines from socket and print to stdout; exit on disconnect or error."""
    try:
        with sock.makefile('r') as infile:
            for line in infile:
                msg = line.rstrip()
                if msg.startswith("AUCTION_START|"):
                    parts = msg.split("|")
                    print(f"\n✓ Auction started! Item: {parts[1]}  |  Minimum bid: {parts[2]}")
                elif msg.startswith("BID_UPDATE|"):
                    parts = msg.split("|")
                    print(f"\n📈 New highest bid: {parts[1]} by {parts[2]}")
                elif msg.startswith("AUCTION_END|WINNER|"):
                    parts = msg.split("|")
                    print(f"\n🏆 Auction ended! Winner: {parts[2]} with a bid of {parts[3]}")
                elif msg == "AUCTION_END|NO_WINNER":
                    print("\n🏁 Auction ended with no winner.")
                elif msg == "ALREADY_ACTIVE":
                    print("\n⚠ An auction is already running.")
                elif msg.startswith("ERROR|"):
                    err = msg.split("|", 1)[1]
                    print(f"\n⚠ {err}")
                else:
                    print(f"\n[SERVER] {msg}")
    except OSError:
        pass
    finally:
        stop_event.set()


def send_loop(sock, stop_event):
    """Interactive prompt loop — guides the auctioneer through commands."""
    print("=== Auctioneer Console ===")
    print("Commands:  1) Start auction   2) Close auction   3) Quit")
    print()

    while not stop_event.is_set():
        try:
            choice = input("Command (1/2/3): ").strip()
        except EOFError:
            break

        if choice == "1":
            try:
                item = input("  Item name: ").strip()
                if not item:
                    print("  Item name cannot be empty.")
                    continue
                min_bid = input("  Minimum bid: ").strip()
                float(min_bid)  # validate
                sock.sendall(f"SUBMIT|{item}|{min_bid}\n".encode("utf-8"))
            except ValueError:
                print("  Invalid bid amount — must be a number.")
            except OSError:
                print("  Connection lost.")
                break

        elif choice == "2":
            try:
                sock.sendall(b"CLOSE\n")
            except OSError:
                print("  Connection lost.")
                break

        elif choice == "3":
            break

        else:
            print("  Enter 1, 2, or 3.")


if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 9999

    try:
        sock = connect(host, port)
    except ConnectionRefusedError:
        print(f"Could not connect to server at {host}:{port}. Is the server running?")
        sys.exit(1)

    print(f"Connected to server at {host}:{port}")

    stop_event = threading.Event()
    receive_thread = threading.Thread(target=receive_loop, args=(sock, stop_event), daemon=True)
    receive_thread.start()

    send_loop(sock, stop_event)
    sock.close()
