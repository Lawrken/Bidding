# Implementation Plan: Real-Time Bidding System

## Overview

Implement a TCP-based auction platform in pure Python using only `socket` and `threading` standard library modules. The system consists of three files: `server.py` (central server with all auction logic), `auctioneer.py` (privileged client), and `client.py` (bidder client). Implementation proceeds bottom-up: core data models and logic first, then the server networking layer, then the client programs.

## Tasks

- [x] 1. Set up project structure and testing framework
  - Create `server.py`, `auctioneer.py`, and `client.py` as empty module stubs
  - Create `tests/` directory with `__init__.py`
  - Install `hypothesis` for property-based testing (`pip install hypothesis`)
  - Create `tests/test_auction_logic.py` and `tests/test_protocol.py` as empty test files
  - _Requirements: 7.1, 7.2, 7.3_

- [x] 2. Implement core data models and auction state
  - [x] 2.1 Implement `AuctionState` class in `server.py`
    - Define fields: `item_name`, `minimum_bid`, `current_highest_bid`, `current_leader`, `auction_active`
    - Initialize with `auction_active=False`, `current_highest_bid=0`, all others `None`
    - Add a `threading.Lock` as an instance attribute
    - _Requirements: 2.3, 4.2, 6.5_

  - [x] 2.2 Implement `ClientRegistry` class in `server.py`
    - Define fields: `clients` (dict mapping socket to username or `None`), `auctioneer_socket`
    - Add a `threading.Lock` as an instance attribute
    - _Requirements: 1.2, 1.3, 2.5_

  - [ ]* 2.3 Write property test for auction start initializes state correctly
    - **Property 5: Auction start initializes state correctly**
    - **Validates: Requirements 2.3**
    - Generate random item names and minimum bid values using `hypothesis`
    - Call the auction start logic and assert `auction_active=True`, `current_highest_bid=minimum_bid`, `current_leader=None`, `item_name` matches submitted name

  - [ ]* 2.4 Write property test for auction state reset after close
    - **Property 6: Auction state reset after close**
    - **Validates: Requirements 6.5**
    - Generate a random active auction state with arbitrary item, bids, and leader
    - Call the close/reset logic and assert `auction_active=False`, `item_name=None`, `current_leader=None`, `current_highest_bid=0`

- [x] 3. Implement message protocol formatting and parsing
  - [x] 3.1 Implement message formatting functions in `server.py`
    - Write functions to produce each server-to-client message string (e.g., `fmt_auction_start`, `fmt_bid_update`, `fmt_auction_end_winner`, `fmt_auction_end_no_winner`, `fmt_bid_rejected`, etc.)
    - All messages use `|` delimiter and are terminated with `\n`
    - _Requirements: 7.4_

  - [x] 3.2 Implement message parsing helpers
    - Write a `parse_message(line)` function that splits on `|` and returns `(msg_type, fields)`
    - Handle malformed input by returning an `ERROR` type
    - _Requirements: 7.4_

  - [ ]* 3.3 Write property test for message protocol round-trip
    - **Property 7: Message parse round-trip**
    - **Validates: Requirements 7.4**
    - Generate random valid field values (item names, usernames, bid amounts) for each message type
    - Format using the server's formatting functions, then parse with `parse_message`
    - Assert that the type prefix and all payload fields are recovered exactly

  - [ ]* 3.4 Write unit tests for message formatting and parsing
    - Test each message type serializes to the expected `|`-delimited string
    - Test `parse_message` correctly extracts type and fields for all message types
    - Test malformed input returns an error type
    - _Requirements: 7.4_

- [x] 4. Implement bid validation and auction lifecycle logic
  - [x] 4.1 Implement `process_bid(amount, username, auction_state)` function in `server.py`
    - Accept a bid only if `amount > current_highest_bid` and `amount >= minimum_bid` and `auction_active` is `True`
    - On acceptance: update `current_highest_bid` and `current_leader` under the lock
    - On rejection: return a rejection reason without mutating state
    - _Requirements: 4.1, 4.2, 4.4, 4.5, 4.6_

  - [ ]* 4.2 Write property test for bid acceptance monotonicity
    - **Property 1: Bid acceptance monotonicity**
    - **Validates: Requirements 4.2**
    - Generate a random auction state and a bid amount strictly greater than `current_highest_bid`
    - Process the bid and assert `current_highest_bid` equals the submitted amount and `current_leader` equals the bidder's username

  - [ ]* 4.3 Write property test for bid rejection preserves state
    - **Property 2: Bid rejection preserves state**
    - **Validates: Requirements 4.4, 4.5**
    - Generate a random auction state and a bid amount ≤ `current_highest_bid` or < `minimum_bid`
    - Process the bid and assert `current_highest_bid` and `current_leader` are unchanged

  - [x] 4.4 Implement `start_auction(item_name, minimum_bid, auction_state)` function in `server.py`
    - Set `auction_active=True`, `item_name`, `minimum_bid`, `current_highest_bid=minimum_bid`, `current_leader=None` under the lock
    - Return an error if an auction is already active
    - _Requirements: 2.3, 2.4_

  - [x] 4.5 Implement `close_auction(auction_state)` function in `server.py`
    - Determine winner: if `current_leader` is not `None`, return winner info; otherwise return no-winner
    - Reset state: `auction_active=False`, `item_name=None`, `current_leader=None`, `current_highest_bid=0`
    - _Requirements: 6.1, 6.3, 6.4, 6.5_

  - [ ]* 4.6 Write unit tests for bid validation and auction lifecycle
    - Test bids below `minimum_bid`, equal to `current_highest_bid`, and above `current_highest_bid`
    - Test `start_auction` when auction already active (should reject)
    - Test `close_auction` with bids placed (winner declared) and without (no winner)
    - _Requirements: 4.1, 4.2, 4.4, 4.5, 2.4, 6.3, 6.4_

- [x] 5. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Implement username registration logic
  - [x] 6.1 Implement `register_username(username, conn, registry)` function in `server.py`
    - Check for duplicate usernames across all values in `registry.clients` under the lock
    - On success: update `registry.clients[conn]` to the username and return `USERNAME_OK`
    - On duplicate: return `USERNAME_TAKEN` without mutating the registry
    - _Requirements: 3.2, 3.3_

  - [ ]* 6.2 Write property test for username uniqueness invariant
    - **Property 3: Username uniqueness invariant**
    - **Validates: Requirements 3.3**
    - Generate a random sequence of username registration attempts including duplicates using mock sockets
    - Process each through `register_username` and assert the set of registered usernames has no duplicates at any point
    - Assert duplicate attempts are rejected and leave the registry unchanged

  - [ ]* 6.3 Write unit tests for username registration
    - Test successful registration, duplicate rejection, and registry state after each operation
    - _Requirements: 3.2, 3.3_

- [x] 7. Implement broadcast function
  - [x] 7.1 Implement `broadcast(message, registry)` function in `server.py`
    - Take a snapshot of all sockets in `registry.clients` (plus `auctioneer_socket`) under the lock
    - Release the lock before iterating and sending to avoid holding it during I/O
    - Catch `OSError` per socket and skip failed sends without crashing
    - _Requirements: 5.1, 5.2, 5.3_

  - [ ]* 7.2 Write property test for broadcast completeness
    - **Property 4: Broadcast completeness**
    - **Validates: Requirements 4.3, 5.1, 5.2**
    - Generate a random registry of mock client sockets
    - Call `broadcast` with a random message and assert every socket in the registry received exactly one call with that message

  - [ ]* 7.3 Write unit tests for broadcast
    - Test that all connected clients receive the message
    - Test that a failed send to one socket does not prevent delivery to others
    - _Requirements: 5.1, 5.3_

- [x] 8. Implement per-connection handler and server networking
  - [x] 8.1 Implement `handle_auctioneer_message(msg, conn, auction_state, registry)` in `server.py`
    - Dispatch `SUBMIT` messages to `start_auction`, broadcast `AUCTION_START` on success, send `ALREADY_ACTIVE` on failure
    - Dispatch `CLOSE` messages to `close_auction`, broadcast `AUCTION_END` result
    - Send `ERROR|Unknown command` for unrecognized message types
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 6.1, 6.3, 6.4_

  - [x] 8.2 Implement `handle_bidder_message(msg, conn, username, auction_state, registry)` in `server.py`
    - Dispatch `USERNAME` messages to `register_username`, send `WELCOME` prompt on connect
    - Dispatch `BID` messages to `process_bid`, broadcast `BID_UPDATE` on acceptance, send `BID_REJECTED` on rejection
    - Send `NO_AUCTION` if no auction is active when a bid is placed
    - Send `ERROR|Invalid bid amount` if bid cannot be parsed as a positive float
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7_

  - [x] 8.3 Implement `handle_client(conn, addr, auction_state, registry)` thread function in `server.py`
    - Read lines from the socket using `socket.makefile()`
    - Detect role from first message: `ROLE|AUCTIONEER` routes to auctioneer handler; anything else routes to bidder handler
    - On disconnect or `OSError`: remove client from registry and exit thread cleanly
    - _Requirements: 1.2, 1.3, 2.1, 2.5_

  - [x] 8.4 Implement `start_server(host, port)` in `server.py`
    - Bind TCP socket, set `SO_REUSEADDR`, call `listen()`
    - Loop: call `accept()`, spawn a daemon thread running `handle_client` for each connection
    - Catch exceptions from `accept()`, log the error, and continue the loop
    - _Requirements: 1.1, 1.2, 1.4, 1.5, 7.5_

  - [x] 8.5 Add `if __name__ == "__main__":` entry point to `server.py`
    - Parse host and port from command-line arguments or use defaults (`localhost`, `9999`)
    - Call `start_server(host, port)`
    - _Requirements: 1.1_

- [x] 9. Implement auctioneer client (`auctioneer.py`)
  - [x] 9.1 Implement `connect(host, port)` and `receive_loop(sock)` in `auctioneer.py`
    - `connect`: create TCP socket, connect to server, send `ROLE|AUCTIONEER\n`
    - `receive_loop`: read lines from socket in a loop and print them; exit on disconnect
    - _Requirements: 2.1, 7.2_

  - [x] 9.2 Implement `send_loop(sock)` and `__main__` entry point in `auctioneer.py`
    - `send_loop`: read lines from stdin and send each to the server
    - Start `receive_loop` in a daemon thread, then run `send_loop` in the main thread
    - Parse host/port from command-line args or use defaults
    - _Requirements: 2.2, 6.1, 7.2_

- [x] 10. Implement bidder client (`client.py`)
  - [x] 10.1 Implement `connect(host, port)` and `receive_loop(sock)` in `client.py`
    - `connect`: create TCP socket and connect to server (no role identifier sent)
    - `receive_loop`: read lines from socket in a loop and print them; exit on disconnect
    - _Requirements: 3.1, 7.3_

  - [x] 10.2 Implement `send_loop(sock)` and `__main__` entry point in `client.py`
    - `send_loop`: read lines from stdin and send each to the server
    - Start `receive_loop` in a daemon thread, then run `send_loop` in the main thread
    - Parse host/port from command-line args or use defaults
    - _Requirements: 3.2, 4.1, 7.3_

- [x] 11. Implement optional timer-based auction close
  - [x] 11.1 Add timer support to `start_auction` in `server.py`
    - Accept an optional `duration` parameter
    - If provided, create a `threading.Timer` that calls `close_auction` and broadcasts the result when it fires
    - Store the timer reference on `AuctionState` so it can be cancelled
    - _Requirements: 6.2_

  - [x] 11.2 Cancel timer on manual close in `handle_auctioneer_message`
    - When `CLOSE` is received, call `timer.cancel()` if a timer is active before calling `close_auction`
    - _Requirements: 6.1, 6.2_

- [x] 12. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 13. Write integration tests
  - [ ]* 13.1 Write integration test for full auction flow
    - Start a real server in a background thread on a random port
    - Connect mock auctioneer and bidder sockets and verify: item submission → bid placement → winner declaration
    - Assert all broadcast messages are received by all connected clients
    - _Requirements: 2.3, 4.2, 4.3, 5.1, 6.3_

  - [ ]* 13.2 Write integration test for concurrent bidding
    - Connect multiple bidder threads simultaneously and have them bid concurrently
    - Assert only one bid wins per round and the final `AuctionState` is consistent (no race conditions)
    - _Requirements: 1.5, 4.2, 5.3_

  - [ ]* 13.3 Write integration test for disconnection handling
    - Connect a bidder, disconnect it mid-auction, and assert the server continues operating without error
    - Assert the disconnected client is removed from the registry
    - _Requirements: 1.3, 1.4_

- [ ] 14. Final checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation at logical boundaries
- Property tests use `hypothesis` and validate universal correctness properties (Properties 1–7 from the design)
- Unit tests validate specific examples and edge cases
- The server is the only file with shared mutable state; all other logic is stateless and easy to test in isolation
