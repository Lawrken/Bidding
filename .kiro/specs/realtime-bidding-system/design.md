# Design Document

## Overview

The real-time bidding system is a TCP-based auction platform implemented in pure Python using only the `socket` and `threading` standard library modules. It follows a client-server architecture with three distinct roles: a central **Server** (`server.py`) that manages all state and communication, an **Auctioneer** (`auctioneer.py`) that submits items and controls auction lifecycle, and **Bidders** (`client.py`) that register usernames and compete by placing bids.

The Server is the single source of truth for all auction state. It accepts concurrent TCP connections, routes messages based on client role, validates bids, and broadcasts updates to all connected clients in real time. The design prioritizes simplicity, correctness, and thread safety using only Python's standard library.

---

## Architecture

The system uses a **hub-and-spoke** topology: all clients connect to the central Server, and no direct client-to-client communication occurs.

```mermaid
graph TD
    A[auctioneer.py] -- TCP --> S[server.py]
    B1[client.py - Bidder 1] -- TCP --> S
    B2[client.py - Bidder 2] -- TCP --> S
    B3[client.py - Bidder N] -- TCP --> S
    S -- broadcast --> A
    S -- broadcast --> B1
    S -- broadcast --> B2
    S -- broadcast --> B3
```

**Threading model:**

```mermaid
sequenceDiagram
    participant Main as Main Thread (accept loop)
    participant T1 as Client Thread 1
    participant T2 as Client Thread 2
    participant State as Shared Auction State

    Main->>T1: spawn thread for Auctioneer
    Main->>T2: spawn thread for Bidder
    T1->>State: submit item (acquire lock)
    State-->>T1: lock released
    T2->>State: place bid (acquire lock)
    State-->>T2: lock released
    T2->>T1: broadcast update (iterate clients)
    T2->>T2: broadcast update (iterate clients)
```

The main thread runs the `accept()` loop. Each accepted connection gets its own daemon thread. All mutations to shared auction state are protected by a `threading.Lock`. Broadcasts iterate the connected-clients list under the lock to get a snapshot, then send messages outside the lock to avoid holding it during I/O.

---

## Components and Interfaces

### server.py

The server module contains three logical units:

**`AuctionState`** — a data class (or plain class) holding all mutable auction data, protected by a single `threading.Lock`:

```python
class AuctionState:
    item_name: str | None
    minimum_bid: float
    current_highest_bid: float
    current_leader: str | None   # username
    auction_active: bool
    lock: threading.Lock
```

**`ClientRegistry`** — tracks all connected clients and the auctioneer connection:

```python
class ClientRegistry:
    clients: dict[socket.socket, str | None]  # socket -> username (None if unregistered)
    auctioneer_socket: socket.socket | None
    lock: threading.Lock
```

**`handle_client(conn, addr, auction_state, registry)`** — the per-connection thread function. Reads lines from the socket, dispatches to role-specific handlers:

- `handle_auctioneer_message(msg, conn, auction_state, registry)`
- `handle_bidder_message(msg, conn, username, auction_state, registry)`

**`broadcast(message, registry)`** — sends a message string to all sockets in the registry (both bidders and auctioneer).

**`start_server(host, port)`** — binds the socket, starts the accept loop, spawns threads.

### auctioneer.py

A simple interactive client that:
1. Connects to the server and sends the auctioneer identification message.
2. Reads user input from stdin and sends commands to the server.
3. Runs a background thread to receive and print server messages.

Key functions:
- `connect(host, port) -> socket`
- `send_loop(sock)` — reads stdin, sends lines to server
- `receive_loop(sock)` — receives and prints server messages

### client.py

A bidder client that:
1. Connects to the server (no special identifier — server treats it as a bidder).
2. Prompts for a username and sends it.
3. Reads user input (bid amounts) and sends them.
4. Runs a background thread to receive and print server messages.

Key functions:
- `connect(host, port) -> socket`
- `send_loop(sock)` — reads stdin, sends lines to server
- `receive_loop(sock)` — receives and prints server messages

---

## Data Models

### Message Protocol

All messages are UTF-8 encoded text lines terminated by `\n`. The server and clients use `socket.makefile()` or manual `recv`/`send` with line buffering. Each message has a **type prefix** followed by a `|` delimiter and payload fields separated by `|`.

#### Client → Server Messages

| Message | Format | Sent by |
|---|---|---|
| Role identification | `ROLE\|AUCTIONEER` | auctioneer.py on connect |
| Submit item | `SUBMIT\|<item_name>\|<min_bid>` | Auctioneer |
| Close auction | `CLOSE` | Auctioneer |
| Register username | `USERNAME\|<name>` | Bidder (first message) |
| Place bid | `BID\|<amount>` | Bidder |

#### Server → Client Messages

| Message | Format | Meaning |
|---|---|---|
| Welcome (bidder) | `WELCOME\|Enter a username:` | Prompt for username |
| Username accepted | `USERNAME_OK\|<name>` | Registration confirmed |
| Username taken | `USERNAME_TAKEN\|<name>` | Try another name |
| Auction started | `AUCTION_START\|<item>\|<min_bid>` | New auction broadcast |
| Bid update | `BID_UPDATE\|<amount>\|<leader>` | New highest bid broadcast |
| Bid rejected | `BID_REJECTED\|<reason>` | Private rejection |
| Auction ended (winner) | `AUCTION_END\|WINNER\|<username>\|<amount>` | Winner broadcast |
| Auction ended (no winner) | `AUCTION_END\|NO_WINNER` | No bids broadcast |
| No auction active | `NO_AUCTION` | Informational |
| Auction already active | `ALREADY_ACTIVE` | Rejection to auctioneer |
| Error | `ERROR\|<message>` | Generic error |

### AuctionState fields

```
item_name:            str | None   — name of the item being auctioned
minimum_bid:          float        — minimum acceptable bid (set by auctioneer)
current_highest_bid:  float        — highest valid bid so far (starts at minimum_bid)
current_leader:       str | None   — username of current highest bidder
auction_active:       bool         — whether an auction is currently running
```

### ClientRegistry fields

```
clients:              dict[socket, str|None]  — all connected sockets mapped to username
auctioneer_socket:    socket | None           — the auctioneer's socket, if connected
```

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Bid acceptance monotonicity

*For any* auction state and any bid amount strictly greater than `current_highest_bid`, after the bid is accepted the new `current_highest_bid` SHALL equal the submitted bid amount, and the `current_leader` SHALL be updated to the bidder's username — meaning `current_highest_bid` only ever increases.

**Validates: Requirements 4.2**

### Property 2: Bid rejection preserves state

*For any* auction state and any bid amount that is less than or equal to `current_highest_bid` OR less than `minimum_bid`, after the bid is processed the `current_highest_bid` and `current_leader` SHALL be identical to their values before the bid was submitted.

**Validates: Requirements 4.4, 4.5**

### Property 3: Username uniqueness invariant

*For any* sequence of username registration attempts (including duplicates), at every point in time the set of registered usernames in the client registry SHALL contain no duplicates — a duplicate registration attempt SHALL be rejected and leave the registry unchanged.

**Validates: Requirements 3.3**

### Property 4: Broadcast completeness

*For any* event that triggers a broadcast (auction start, bid update, or auction end) and any snapshot of the client registry at that moment, the broadcast message SHALL be delivered to every socket in that snapshot — no connected client is skipped.

**Validates: Requirements 4.3, 5.1, 5.2**

### Property 5: Auction start initializes state correctly

*For any* valid item submission (item name and minimum bid), after the auction is started `auction_active` SHALL be `True`, `current_highest_bid` SHALL equal `minimum_bid`, `current_leader` SHALL be `None`, and `item_name` SHALL equal the submitted item name.

**Validates: Requirements 2.3**

### Property 6: Auction state reset after close

*For any* active auction state (with arbitrary item name, bids, and leader), after the auction is closed `auction_active` SHALL be `False`, `item_name` SHALL be `None`, `current_leader` SHALL be `None`, and `current_highest_bid` SHALL be `0` — leaving the system ready for a new item submission.

**Validates: Requirements 6.5**

### Property 7: Message protocol round-trip

*For any* valid server-to-client message constructed from arbitrary field values (item names, usernames, bid amounts), formatting the message and then parsing it by splitting on `|` SHALL recover the original type prefix and all payload fields exactly, without loss or corruption.

**Validates: Requirements 7.4**

---

## Error Handling

### Connection errors
- If `accept()` raises an exception, the server logs the error and continues the accept loop (Requirement 1.4).
- If a `send()` or `recv()` call on a client socket raises an `OSError` or `ConnectionResetError`, the client thread catches it, removes the client from the registry, and exits cleanly.
- Disconnected clients are removed from the registry before the next broadcast snapshot is taken.

### Invalid messages
- If a bid cannot be parsed as a positive float, the server sends `ERROR|Invalid bid amount` to that client only (Requirement 4.7).
- If a message type is unrecognized, the server sends `ERROR|Unknown command` to that client only.
- Malformed `SUBMIT` messages (missing fields or non-numeric minimum bid) are rejected with `ERROR|Invalid item submission`.

### Concurrency hazards
- All reads and writes to `AuctionState` and `ClientRegistry` are performed under their respective locks.
- Broadcasts take a snapshot of the client list under the lock, then release the lock before iterating and sending, to avoid holding the lock during potentially slow I/O.
- The auctioneer slot is checked and set atomically under the registry lock to prevent two simultaneous auctioneer connections.

### Timer-based auction close
- The optional auction timer is implemented using `threading.Timer`. If the timer fires, it acquires the auction lock and calls the same close logic as a manual close command.
- If the auctioneer sends `CLOSE` before the timer fires, the timer is cancelled via `timer.cancel()`.

---

## Testing Strategy

### Unit Tests

Unit tests cover the pure logic functions in isolation, using mock sockets and in-memory state objects:

- **Bid validation logic**: test that bids below `minimum_bid`, equal to `current_highest_bid`, and above `current_highest_bid` are handled correctly with specific examples.
- **Username registration**: test duplicate username rejection, successful registration, and the state of the registry after each operation.
- **Message parsing**: test that each message type is correctly parsed from its wire format string.
- **Message formatting**: test that each server message type serializes to the expected `|`-delimited string.
- **Auction close logic**: test winner declaration when bids exist, and no-winner broadcast when no bids above minimum were placed.

### Property-Based Tests

Property-based tests use [Hypothesis](https://hypothesis.readthedocs.io/) to verify universal correctness properties across randomly generated inputs. Each test runs a minimum of 100 iterations.

**Property 1 — Bid acceptance monotonicity**
Tag: `Feature: realtime-bidding-system, Property 1: current_highest_bid only increases`
Generate a random auction state and a bid amount strictly greater than `current_highest_bid`. Process the bid through the validation/update function. Assert that `current_highest_bid` equals the submitted bid and `current_leader` equals the bidder's username.

**Property 2 — Bid rejection preserves state**
Tag: `Feature: realtime-bidding-system, Property 2: state unchanged on rejected bid`
Generate a random auction state and a bid amount that is ≤ `current_highest_bid` or < `minimum_bid`. Process the bid. Assert that `current_highest_bid` and `current_leader` are identical before and after.

**Property 3 — Username uniqueness invariant**
Tag: `Feature: realtime-bidding-system, Property 3: all registered usernames are distinct`
Generate a random sequence of username registration attempts (including duplicates). Process each through the registration logic. Assert that the set of registered usernames in the registry has no duplicates at any point, and that duplicate attempts are rejected.

**Property 4 — Broadcast completeness**
Tag: `Feature: realtime-bidding-system, Property 4: broadcast reaches all clients in snapshot`
Generate a random registry of mock client sockets. Call the broadcast function with a random message. Assert that every socket in the registry received exactly one call with the broadcast message.

**Property 5 — Auction start initializes state correctly**
Tag: `Feature: realtime-bidding-system, Property 5: auction start sets correct initial state`
Generate random item names and minimum bid values. Call the auction start function. Assert that `auction_active = True`, `current_highest_bid = minimum_bid`, `current_leader = None`, and `item_name` equals the submitted name.

**Property 6 — Auction state reset after close**
Tag: `Feature: realtime-bidding-system, Property 6: auction state is clean after close`
Generate a random active auction state (with arbitrary item, bids, and leader). Call the close/reset function. Assert that `auction_active = False`, `item_name = None`, `current_leader = None`, and `current_highest_bid = 0`.

**Property 7 — Message protocol round-trip**
Tag: `Feature: realtime-bidding-system, Property 7: message parse round-trip`
Generate random valid field values (item names, usernames, bid amounts) for each message type. Format the message using the server's formatting function. Parse it by splitting on `|`. Assert that the type prefix and all payload fields are recovered exactly.

### Integration Tests

- Start a real server in a background thread, connect mock auctioneer and bidder sockets, and verify end-to-end auction flow: item submission → bid placement → winner declaration.
- Test concurrent bidding: connect multiple bidder threads simultaneously and verify that only one bid wins per round and the final state is consistent.
- Test disconnection handling: connect a bidder, disconnect it mid-auction, and verify the server continues operating without error.
