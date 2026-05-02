"""
server.py — Central TCP server for the real-time bidding system.

Manages all connections, auction state, and message broadcasting.
Uses only Python standard library: socket and threading.
"""

import socket
import threading
import sys


class AuctionState:
    """Holds all mutable auction data, protected by a threading.Lock."""

    def __init__(self):
        self.item_name = None
        self.minimum_bid = None
        self.current_highest_bid = 0
        self.current_leader = None
        self.auction_active = False
        self.timer = None
        self.lock = threading.Lock()


class ClientRegistry:
    """Tracks all connected clients and the auctioneer connection."""

    def __init__(self):
        self.clients = {}          # socket -> username (None if unregistered)
        self.auctioneer_socket = None
        self.lock = threading.Lock()


# ---------------------------------------------------------------------------
# Message formatting functions (server → client)
# All messages use '|' as a delimiter and are terminated with '\n'.
# ---------------------------------------------------------------------------

def fmt_welcome():
    """Prompt a newly connected bidder for a username."""
    return "WELCOME|Enter a username:\n"


def fmt_username_ok(name):
    """Confirm that a username was accepted."""
    return f"USERNAME_OK|{name}\n"


def fmt_username_taken(name):
    """Inform a bidder that the requested username is already in use."""
    return f"USERNAME_TAKEN|{name}\n"


def fmt_auction_start(item, min_bid):
    """Broadcast that a new auction has started."""
    return f"AUCTION_START|{item}|{min_bid}\n"


def fmt_bid_update(amount, leader):
    """Broadcast the new highest bid and the current leader."""
    return f"BID_UPDATE|{amount}|{leader}\n"


def fmt_bid_rejected(reason):
    """Inform a bidder that their bid was rejected."""
    return f"BID_REJECTED|{reason}\n"


def fmt_auction_end_winner(username, amount):
    """Broadcast that the auction ended with a winner."""
    return f"AUCTION_END|WINNER|{username}|{amount}\n"


def fmt_auction_end_no_winner():
    """Broadcast that the auction ended with no bids."""
    return "AUCTION_END|NO_WINNER\n"


def fmt_no_auction():
    """Inform a client that no auction is currently active."""
    return "NO_AUCTION\n"


def fmt_already_active():
    """Inform the auctioneer that an auction is already running."""
    return "ALREADY_ACTIVE\n"


def fmt_error(message):
    """Send a generic error message to a client."""
    return f"ERROR|{message}\n"


# ---------------------------------------------------------------------------
# Message parsing helpers (client → server)
# ---------------------------------------------------------------------------

def parse_message(line):
    """Parse a raw protocol line into (msg_type, fields).

    Strips the trailing newline, splits on '|', and returns a tuple of
    (msg_type, fields) where msg_type is the first token and fields is a
    list of the remaining tokens.

    Returns ("ERROR", ["Empty message"]) for None or empty input.
    Returns ("ERROR", ["Malformed message"]) if splitting yields no parts.
    """
    if not line:
        return ("ERROR", ["Empty message"])

    stripped = line.rstrip("\n")

    if not stripped:
        return ("ERROR", ["Empty message"])

    parts = stripped.split("|")

    if not parts:
        return ("ERROR", ["Malformed message"])

    msg_type = parts[0]
    fields = parts[1:]
    return (msg_type, fields)


# ---------------------------------------------------------------------------
# Auction logic functions
# ---------------------------------------------------------------------------

def process_bid(amount, username, auction_state):
    """Validate and apply a bid to the current auction.

    Acquires auction_state.lock before reading or writing any state.

    Returns:
        ("no_auction", None)          — no auction is currently active
        ("below_minimum", min_bid)    — amount is below the minimum bid
        ("too_low", current_highest)  — amount does not beat the current leader
        ("accepted", amount)          — bid accepted; state updated
    """
    with auction_state.lock:
        if not auction_state.auction_active:
            return ("no_auction", None)

        if amount < auction_state.minimum_bid:
            return ("below_minimum", auction_state.minimum_bid)

        if amount <= auction_state.current_highest_bid:
            return ("too_low", auction_state.current_highest_bid)

        # amount > current_highest_bid — accept the bid
        auction_state.current_highest_bid = amount
        auction_state.current_leader = username
        return ("accepted", amount)


def start_auction(item_name, minimum_bid, auction_state, duration=None):
    """Start a new auction for the given item.

    Acquires auction_state.lock before reading or writing any state.

    Args:
        item_name: Name of the item being auctioned.
        minimum_bid: Minimum acceptable bid amount.
        auction_state: Shared AuctionState instance.
        duration: Optional duration in seconds. If provided, a timer will
                  automatically close the auction after this many seconds.

    Returns:
        ("already_active", None)  — an auction is already running
        ("started", None)         — auction started successfully
    """
    with auction_state.lock:
        if auction_state.auction_active:
            return ("already_active", None)

        auction_state.auction_active = True
        auction_state.item_name = item_name
        auction_state.minimum_bid = minimum_bid
        auction_state.current_highest_bid = minimum_bid
        auction_state.current_leader = None
        auction_state.timer = None

        if duration is not None:
            timer = threading.Timer(duration, close_auction, args=[auction_state])
            timer.start()
            auction_state.timer = timer

        return ("started", None)


def close_auction(auction_state):
    """Close the current auction and reset all state.

    Acquires auction_state.lock before reading or writing any state.
    Captures the winner before resetting so the result can be broadcast.

    Returns:
        ("winner", leader, amount)  — auction ended with a winning bidder
        ("no_winner", None, None)   — auction ended with no valid bids
    """
    with auction_state.lock:
        leader = auction_state.current_leader
        amount = auction_state.current_highest_bid

        # Reset state so the server is ready for the next item
        auction_state.auction_active = False
        auction_state.item_name = None
        auction_state.current_leader = None
        auction_state.current_highest_bid = 0
        auction_state.minimum_bid = None
        auction_state.timer = None

        if leader is not None:
            return ("winner", leader, amount)
        return ("no_winner", None, None)


def register_username(username, conn, registry):
    """Register a username for the given connection.

    Acquires registry.lock before reading or writing any state.

    Checks whether the username is already in use by any connected client
    (ignoring connections that have not yet registered, i.e. None values).

    Returns:
        ("taken", username)  — username already registered; registry unchanged
        ("ok", username)     — username registered; registry.clients[conn] updated
    """
    with registry.lock:
        existing = [u for u in registry.clients.values() if u is not None]
        if username in existing:
            return ("taken", username)

        registry.clients[conn] = username
        return ("ok", username)


def broadcast(message, registry):
    """Send a message to all connected clients and the auctioneer.

    Acquires registry.lock to take a snapshot of all sockets, then releases
    the lock before iterating and sending to avoid holding it during I/O.

    Args:
        message:  A pre-formatted str with a trailing '\\n' terminator.
        registry: A ClientRegistry instance.

    Any socket that raises OSError during send is silently skipped.
    """
    with registry.lock:
        snapshot = list(registry.clients.keys())
        if registry.auctioneer_socket is not None:
            snapshot.append(registry.auctioneer_socket)

    data = message.encode("utf-8")
    for sock in snapshot:
        try:
            sock.sendall(data)
        except OSError:
            pass


def start_server(host, port, auction_state, registry):
    """Start the TCP server and accept incoming connections.

    Creates a TCP socket, binds to (host, port), and listens for connections.
    For each accepted connection, spawns a daemon thread running handle_client.

    Args:
        host: The hostname or IP address to bind to.
        port: The port number to listen on.
        auction_state: Shared AuctionState instance for all connections.
        registry: Shared ClientRegistry instance for all connections.

    The server runs in an infinite accept loop. If accept() raises an exception,
    the error is logged to stderr and the loop continues.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(5)
    print(f"[server] Listening on {host}:{port}", file=sys.stderr)

    while True:
        try:
            conn, addr = sock.accept()
            thread = threading.Thread(
                target=handle_client,
                args=(conn, addr, auction_state, registry),
                daemon=True
            )
            thread.start()
        except Exception as e:
            print(f"[server] Error accepting connection: {e}", file=sys.stderr)
            continue


# ---------------------------------------------------------------------------
# Message handlers
# ---------------------------------------------------------------------------

def handle_auctioneer_message(msg, conn, auction_state, registry):
    """Handle a message from the auctioneer.

    Parses the message and dispatches to auction control functions:
    - SUBMIT|<item>|<min_bid> -> start_auction, broadcast AUCTION_START or send ALREADY_ACTIVE
    - CLOSE -> close_auction, broadcast AUCTION_END result
    - Unknown command -> send ERROR|Unknown command
    """
    msg_type, fields = parse_message(msg)

    if msg_type == "SUBMIT" and len(fields) == 2:
        try:
            min_bid = float(fields[1])
        except ValueError:
            conn.sendall(fmt_error("Invalid item submission").encode("utf-8"))
            return

        # Require at least 2 registered bidders before starting
        with registry.lock:
            registered_bidders = [u for u in registry.clients.values() if u is not None]
        if len(registered_bidders) < 2:
            conn.sendall(
                fmt_error(
                    f"Need at least 2 registered bidders to start (currently {len(registered_bidders)})"
                ).encode("utf-8")
            )
            return

        result = start_auction(fields[0], min_bid, auction_state)
        if result == ("started", None):
            broadcast(fmt_auction_start(fields[0], min_bid), registry)
        else:
            conn.sendall(fmt_already_active().encode("utf-8"))

    elif msg_type == "CLOSE":
        # Cancel any active timer before closing the auction
        with auction_state.lock:
            if auction_state.timer is not None:
                auction_state.timer.cancel()
                auction_state.timer = None
        result = close_auction(auction_state)
        if result[0] == "winner":
            broadcast(fmt_auction_end_winner(result[1], result[2]), registry)
        else:
            broadcast(fmt_auction_end_no_winner(), registry)

    else:
        conn.sendall(fmt_error("Unknown command").encode("utf-8"))


def handle_bidder_message(msg, conn, username, auction_state, registry):
    """Handle a message from a bidder.

    Parses the message and dispatches to appropriate functions:
    - USERNAME|<name> -> register_username, send WELCOME_OK or WELCOME_TAKEN
    - BID|<amount> -> process_bid, broadcast BID_UPDATE or send rejection
    - Unknown command -> send ERROR|Unknown command
    """
    msg_type, fields = parse_message(msg)

    if msg_type == "USERNAME" and len(fields) == 1:
        result = register_username(fields[0], conn, registry)
        if result[0] == "ok":
            conn.sendall(fmt_username_ok(result[1]).encode("utf-8"))
        else:
            conn.sendall(fmt_username_taken(fields[0]).encode("utf-8"))

    elif msg_type == "BID" and len(fields) == 1:
        try:
            amount = float(fields[0])
        except ValueError:
            conn.sendall(fmt_error("Invalid bid amount").encode("utf-8"))
            return

        result = process_bid(amount, username, auction_state)
        if result[0] == "accepted":
            broadcast(fmt_bid_update(result[1], username), registry)
        elif result[0] == "no_auction":
            conn.sendall(fmt_no_auction().encode("utf-8"))
        elif result[0] == "below_minimum":
            conn.sendall(fmt_bid_rejected(f"Must be at least {result[1]}").encode("utf-8"))
        elif result[0] == "too_low":
            conn.sendall(fmt_bid_rejected(f"Must be higher than {result[1]}").encode("utf-8"))
        else:
            conn.sendall(fmt_error("Invalid bid amount").encode("utf-8"))

    else:
        conn.sendall(fmt_error("Unknown command").encode("utf-8"))


def handle_client(conn, addr, auction_state, registry):
    """Handle a single client connection in a dedicated thread.

    Reads lines from the socket, determines the client role from the first
    message, and routes to the appropriate handler loop.

    - ROLE|AUCTIONEER -> auctioneer handler (no username required)
    - Anything else -> bidder handler (requires USERNAME registration first)

    On disconnect or OSError, removes the client from the registry and exits.
    """
    # Register the socket immediately so it can receive broadcasts
    with registry.lock:
        registry.clients[conn] = None  # username not yet assigned

    try:
        with conn.makefile("r") as infile:
            # Read first line to determine role
            first_line = infile.readline()
            msg_type, fields = parse_message(first_line)

            if msg_type == "ROLE" and len(fields) == 1 and fields[0] == "AUCTIONEER":
                # Auctioneer connection — remove from bidder clients, set auctioneer slot
                with registry.lock:
                    del registry.clients[conn]
                    registry.auctioneer_socket = conn

                print(f"[server] Auctioneer connected from {addr}", file=sys.stderr)

                # Auctioneer handler loop
                for line in infile:
                    handle_auctioneer_message(line, conn, auction_state, registry)

            else:
                # Bidder connection — prompt for username
                print(f"[server] Bidder connected from {addr}", file=sys.stderr)
                conn.sendall(fmt_welcome().encode("utf-8"))

                # The first non-ROLE line is treated as the username message
                # Re-process the already-read first_line if it was a USERNAME message,
                # otherwise read the next line.
                if msg_type == "USERNAME" and len(fields) == 1:
                    username_line = first_line
                else:
                    username_line = infile.readline()

                msg_type, fields = parse_message(username_line)

                # Keep prompting until a valid unique username is provided
                while True:
                    if msg_type == "USERNAME" and len(fields) == 1:
                        result = register_username(fields[0], conn, registry)
                        if result[0] == "ok":
                            username = result[1]
                            conn.sendall(fmt_username_ok(username).encode("utf-8"))
                            print(f"[server] Bidder '{username}' registered from {addr}", file=sys.stderr)
                            break
                        else:
                            conn.sendall(fmt_username_taken(fields[0]).encode("utf-8"))
                            username_line = infile.readline()
                            if not username_line:
                                return
                            msg_type, fields = parse_message(username_line)
                    else:
                        conn.sendall(fmt_error("Send: USERNAME|<your_name>").encode("utf-8"))
                        username_line = infile.readline()
                        if not username_line:
                            return
                        msg_type, fields = parse_message(username_line)

                # Send current auction state to the newly registered bidder
                with auction_state.lock:
                    if auction_state.auction_active:
                        conn.sendall(
                            fmt_auction_start(
                                auction_state.item_name, auction_state.minimum_bid
                            ).encode("utf-8")
                        )
                    else:
                        conn.sendall(fmt_no_auction().encode("utf-8"))

                # Bidder handler loop
                for line in infile:
                    handle_bidder_message(line, conn, username, auction_state, registry)

    except OSError:
        pass
    finally:
        # Clean up connection
        with registry.lock:
            if conn in registry.clients:
                del registry.clients[conn]
            if registry.auctioneer_socket is conn:
                registry.auctioneer_socket = None
        try:
            conn.close()
        except OSError:
            pass
        print(f"[server] Connection from {addr} closed", file=sys.stderr)


if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 9999

    auction_state = AuctionState()
    registry = ClientRegistry()

    start_server(host, port, auction_state, registry)
