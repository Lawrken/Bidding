# Requirements Document

## Introduction

A real-time bidding system implemented in Python using TCP sockets and threading. The system consists of three roles: a Server that manages all connections and auction state, an Auctioneer that submits items for auction, and Bidders (clients) that compete by placing bids. The Server broadcasts live updates to all connected clients, enforces bid rules, and declares a winner when the auction ends.

All code is organized into three files: `server.py`, `auctioneer.py`, and `client.py`. No external packages are used — only Python's standard `socket` and `threading` libraries.

## Glossary

- **Server**: The central TCP server process that manages all connections, auction state, and message broadcasting.
- **Auctioneer**: A privileged client that connects to the Server and submits auction items with a minimum bid price, and can close the auction.
- **Bidder**: A client that connects to the Server, receives auction updates, and places bids on the active item.
- **Auction**: A timed or manually closed event during which Bidders compete to place the highest bid on an item.
- **Current_Highest_Bid**: The highest valid bid placed so far in the active Auction; initialized to the minimum bid price.
- **Minimum_Bid**: The lowest acceptable bid price set by the Auctioneer when submitting an item.
- **Winner**: The Bidder who holds the Current_Highest_Bid when the Auction ends.
- **Username**: A unique display name chosen by a Bidder upon connecting to the Server.
- **Broadcast**: Sending a message from the Server to all currently connected clients (both Bidders and the Auctioneer).

---

## Requirements

### Requirement 1: Server Startup and Connection Management

**User Story:** As a developer, I want to run the Server in a terminal so that Bidders and the Auctioneer can connect to it over TCP.

#### Acceptance Criteria

1. THE Server SHALL listen for incoming TCP connections on a configurable host and port.
2. WHEN a new client connects, THE Server SHALL accept the connection and spawn a dedicated thread to handle that client.
3. WHEN a client disconnects, THE Server SHALL remove that client from the active connection list and release associated resources.
4. IF the Server encounters an error accepting a connection, THEN THE Server SHALL log the error and continue accepting new connections.
5. THE Server SHALL support any number of simultaneous Bidder connections.

---

### Requirement 2: Auctioneer Connection and Item Submission

**User Story:** As an Auctioneer, I want to connect to the Server and submit an item with a minimum bid so that a new Auction can begin.

#### Acceptance Criteria

1. WHEN the Auctioneer connects, THE Server SHALL authenticate the connection as the Auctioneer role using a designated identifier sent by `auctioneer.py`.
2. THE Auctioneer SHALL submit an item name and a minimum bid price to the Server to start an Auction.
3. WHEN the Server receives a valid item submission, THE Server SHALL set the Current_Highest_Bid to the Minimum_Bid and broadcast the item name and Minimum_Bid to all connected Bidders.
4. IF an Auction is already active, THEN THE Server SHALL reject a new item submission from the Auctioneer and notify the Auctioneer that an Auction is already in progress.
5. THE Server SHALL allow only one active Auctioneer connection at a time.

---

### Requirement 3: Bidder Connection and Username Registration

**User Story:** As a Bidder, I want to connect to the Server and register a username so that my bids are identified by name.

#### Acceptance Criteria

1. WHEN a Bidder connects, THE Server SHALL prompt the Bidder to enter a Username.
2. WHEN the Bidder submits a Username, THE Server SHALL register that Username for the connection and acknowledge registration.
3. IF a submitted Username is already in use by another connected Bidder, THEN THE Server SHALL reject it and prompt the Bidder to choose a different Username.
4. WHEN a Bidder successfully registers, THE Server SHALL send the Bidder the current item name and Current_Highest_Bid if an Auction is active.
5. IF no Auction is active when a Bidder connects, THEN THE Server SHALL notify the Bidder that no Auction is currently running.

---

### Requirement 4: Bid Placement and Validation

**User Story:** As a Bidder, I want to place a bid on the active item so that I can compete to win the Auction.

#### Acceptance Criteria

1. WHEN a registered Bidder submits a bid, THE Server SHALL parse the bid as a positive numeric value.
2. WHEN a bid is strictly greater than the Current_Highest_Bid, THE Server SHALL update the Current_Highest_Bid to the new bid amount and record the bidding Bidder as the current leader.
3. WHEN the Current_Highest_Bid is updated, THE Server SHALL broadcast the new Current_Highest_Bid and the leading Bidder's Username to all connected clients.
4. IF a submitted bid is less than or equal to the Current_Highest_Bid, THEN THE Server SHALL reject the bid and send a rejection message only to the Bidder who submitted it.
5. IF a submitted bid is less than the Minimum_Bid, THEN THE Server SHALL reject the bid and send a rejection message only to the Bidder who submitted it.
6. IF no Auction is active when a Bidder submits a bid, THEN THE Server SHALL notify only that Bidder that no Auction is currently running.
7. IF a bid value cannot be parsed as a positive number, THEN THE Server SHALL send an error message only to the Bidder who submitted it.

---

### Requirement 5: Real-Time Broadcast of Auction Updates

**User Story:** As a Bidder, I want to receive live updates whenever a new highest bid is placed so that I can make informed bidding decisions.

#### Acceptance Criteria

1. WHEN the Current_Highest_Bid changes, THE Server SHALL broadcast the updated bid amount and leading Bidder's Username to all connected clients within 500ms of the bid being accepted.
2. WHEN a new Auction starts, THE Server SHALL broadcast the item name and Minimum_Bid to all connected clients.
3. THE Server SHALL deliver broadcast messages to all connected clients concurrently using threading.

---

### Requirement 6: Auction Termination

**User Story:** As an Auctioneer, I want to end the Auction either manually or by timer so that a Winner is declared.

#### Acceptance Criteria

1. WHEN the Auctioneer sends a close command, THE Server SHALL end the active Auction immediately.
2. WHERE a timer-based Auction duration is configured, WHEN the timer expires, THE Server SHALL end the active Auction automatically.
3. WHEN the Auction ends and at least one bid above the Minimum_Bid has been placed, THE Server SHALL broadcast the Winner's Username and winning bid amount to all connected clients.
4. WHEN the Auction ends and no bids above the Minimum_Bid have been placed, THE Server SHALL broadcast a message indicating no Winner was determined.
5. WHEN the Auction ends, THE Server SHALL reset the auction state so that the Auctioneer can submit a new item.

---

### Requirement 7: Message Protocol and File Organization

**User Story:** As a developer, I want a clear message protocol and separated source files so that the system is maintainable and easy to run.

#### Acceptance Criteria

1. THE Server SHALL implement all connection management, auction logic, and broadcasting in `server.py`.
2. THE Auctioneer client SHALL be implemented in `auctioneer.py` using Python's `socket` and `threading` libraries only.
3. THE Bidder client SHALL be implemented in `client.py` using Python's `socket` and `threading` libraries only.
4. THE Server SHALL use a defined text-based message protocol with consistent delimiters so that all clients can parse Server messages without ambiguity.
5. THE Server SHALL use Python's `threading` library to handle concurrent client connections without blocking the main accept loop.
