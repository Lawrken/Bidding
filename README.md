# Real-Time Bidding System

A TCP-based real-time auction system built in Python using only the standard library (`socket` and `threading`). Three roles communicate over a central server: an **Auctioneer** who controls the auction, **Bidders** who compete, and the **Server** that manages everything.

---

## Project Structure

```
server.py       — Central TCP server (run this first)
auctioneer.py   — Auctioneer client (one per auction)
client.py       — Bidder client (run as many as you want)
tests/
  test_integration.py  — Integration tests
```

---

## Requirements

- Python 3.9+
- No external packages needed to **run** the system
- `pytest` and `hypothesis` needed to **run tests** (`pip install pytest hypothesis`)

---

## How to Run

Open **three or more terminals** in the project directory.

### Terminal 1 — Start the server
```bash
python server.py
```
Listens on `localhost:9999` by default. Custom host/port:
```bash
python server.py 0.0.0.0 8888
```

### Terminal 2 — Start the auctioneer
```bash
python auctioneer.py
```
You'll see a menu:
```
Command (1/2/3): 1
  Item name: Vintage Watch
  Minimum bid: 100
```
- `1` — Start a new auction (requires at least 2 registered bidders)
- `2` — Close the current auction and declare a winner
- `3` — Quit

### Terminal 3, 4, ... — Start bidders
```bash
python client.py
```
Enter a username when prompted, then type numbers to place bids:
```
Enter your username: alice
150
200
```

---

## How It Works

1. Start the server
2. Connect 2+ bidder clients — each registers a unique username
3. Connect the auctioneer and start an auction (item name + minimum bid)
4. All bidders receive a broadcast: `🔔 Auction started!`
5. Bidders place bids — each new highest bid is broadcast to everyone in real time
6. Bids below the minimum or below the current highest are rejected privately
7. Auctioneer closes the auction — winner is broadcast to all connected clients
8. Auction state resets and a new item can be submitted

---

## Message Protocol

All messages are UTF-8 text lines delimited by `|` and terminated with `\n`.

### Client → Server
| Message | Sender |
|---|---|
| `ROLE\|AUCTIONEER` | auctioneer.py on connect |
| `SUBMIT\|<item>\|<min_bid>` | Auctioneer |
| `CLOSE` | Auctioneer |
| `USERNAME\|<name>` | Bidder (first message) |
| `BID\|<amount>` | Bidder |

### Server → Client (broadcasts and private messages)
| Message | Meaning |
|---|---|
| `WELCOME\|Enter a username:` | Prompt for username |
| `USERNAME_OK\|<name>` | Registration confirmed |
| `USERNAME_TAKEN\|<name>` | Try another name |
| `AUCTION_START\|<item>\|<min_bid>` | New auction started (broadcast) |
| `BID_UPDATE\|<amount>\|<leader>` | New highest bid (broadcast) |
| `BID_REJECTED\|<reason>` | Bid rejected (private) |
| `AUCTION_END\|WINNER\|<name>\|<amount>` | Winner declared (broadcast) |
| `AUCTION_END\|NO_WINNER` | No bids placed (broadcast) |
| `NO_AUCTION` | No auction currently running |
| `ALREADY_ACTIVE` | Auction already in progress |
| `ERROR\|<message>` | Generic error |

---

## Running Tests

```bash
pip install pytest hypothesis
python -m pytest tests/ -v
```

---

## Architecture Notes

- **Hub-and-spoke**: all clients connect to the central server; no direct client-to-client communication
- **Threading**: each client connection gets a dedicated daemon thread; the main thread runs the accept loop
- **Thread safety**: `AuctionState` and `ClientRegistry` each have a `threading.Lock`; broadcasts snapshot the client list under the lock then send outside it to avoid blocking I/O
- **Timer support**: `start_auction()` accepts an optional `duration` (seconds) to auto-close via `threading.Timer`
- **Minimum bidders**: the server enforces at least 2 registered bidders before an auction can start

---

## For the Next Developer

The core logic is cleanly separated in `server.py`:

| Function | Purpose |
|---|---|
| `AuctionState` | All mutable auction data + lock |
| `ClientRegistry` | Connected sockets → usernames + lock |
| `start_auction()` | Start auction, optional timer |
| `close_auction()` | End auction, reset state, return winner |
| `process_bid()` | Validate and apply a bid |
| `register_username()` | Register bidder, enforce uniqueness |
| `broadcast()` | Send to all clients (snapshot pattern) |
| `handle_auctioneer_message()` | Dispatch SUBMIT / CLOSE |
| `handle_bidder_message()` | Dispatch USERNAME / BID |
| `handle_client()` | Per-connection thread entry point |
| `start_server()` | Bind, listen, accept loop |

Possible next steps:
- Add a timer option in the auctioneer UI (e.g. `SUBMIT|Watch|100|60` for 60-second auction)
- Persist auction history to a file or database
- Add a web frontend using WebSockets
- Add authentication for the auctioneer role
