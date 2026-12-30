# Restaurant Order Automation Agent — Specification

## Overview
Build a restaurant order management AI agent using **LangGraph**. When the application runs, the user enters a food or beverage order in natural language, and the agent extracts the items, checks menu availability, handles partial stock or unavailable items, and simulates cooking and serving with retry limits.

## Architecture & Workflow

1. **Receive & Parse Order (`receive_order`)**
   - Takes the user's input and extracts a list of ordered items (`dish_name` and `required_quantity`).
   - Uses an LLM (Groq JSON extraction) when configured, with an offline deterministic parser fallback.
   - If the input is unrelated to food or beverages, the assistant politely informs the user that it is a restaurant ordering assistant and asks for a valid food/beverage order.

2. **Check Inventory (`order_confirm`)**
   - Looks up each requested dish in the restaurant menu and writes `available_quantity` (`0` if the dish is not on the menu or out of stock).
   - Sets `status` to one of three cases:
     - `confirmed`: All requested items have `available_quantity >= required_quantity`. Routes to `cook`.
     - `partial`: At least one item has `available_quantity > 0`, but at least one item has insufficient stock. Prompts the user to either accept the available quantities or place a new order.
     - `unavailable`: No requested items are available (`available_quantity == 0` for all items). Prompts the user to place a new order.
   - Order placement/re-entry is limited to **3 attempts** (`order_retry_attempts = 3`). If all 3 attempts are exhausted without a valid/confirmed order, the assistant apologizes and routes to `END` with `status = "failed"`.

3. **Partial Order Decision (`partial_order_decision`)**
   - If the user confirms (`yes` / `confirm` / `go ahead`), adjusts `required_quantity` to `min(required_quantity, available_quantity)` for in-stock items, sets `status = "confirmed"`, and routes to `cook`.
   - If the user rejects (`no` / `reject` / `cancel`) and still has `order_retry_attempts > 0`, prompts for a new order; otherwise fails and routes to `END`.

4. **Cook (`cook`)**
   - Simulates cooking with a **35% chance of failure** and **65% chance of success**.
   - On success: sets `status = "ready"` and routes to `serve`.
   - On failure: decrements `cook_retry_attempts` (starts at `2` total attempts = 1 initial try + 1 retry).
     - If attempts remain, retries cooking.
     - If attempts are exhausted (`0`), issues an apology, sets `status = "failed"`, and routes to `END`.

5. **Serve (`serve`)**
   - Simulates serving with a **35% chance of failure** and **65% chance of success**.
   - On success: sets `status = "complete"`, tells the user their order is complete, and routes to `END`.
   - On failure: decrements `serve_retry_attempts` (starts at `2` total attempts = 1 initial try + 1 retry).
     - If `serve_retry_attempts > 0` and `cook_retry_attempts > 0`, routes back to `cook` to re-prepare and retry serving.
     - If either `serve_retry_attempts` or `cook_retry_attempts` is exhausted (`0`), issues an apology, sets `status = "failed"`, and routes to `END`.

## LangGraph State (`RestaurantState`)

- `messages`: `Annotated[list, add_messages]` — conversation history between user and assistant.
- `order`: `list[OrderItem]` — each item contains:
  - `dish_name: str`
  - `required_quantity: int`
  - `available_quantity: int`
- `status: str` — current workflow status (`received`, `confirmed`, `partial`, `unavailable`, `invalid`, `cooking_failed`, `ready`, `serving_failed`, `complete`, `failed`).
- `order_retry_attempts: int` — starts at `3`.
- `cook_retry_attempts: int` — starts at `2`.
- `serve_retry_attempts: int` — starts at `2`.
- `final_result: str` — final summary of whether the order succeeded or failed.
- `awaiting_user: bool` — whether the CLI should prompt the user for the next input.
- `user_input: str` — latest raw input from the user.

## Test Scenarios
1. **Happy path:** User orders `"2 pizzas and 1 coffee"` (in stock) → `confirmed` → `cook` succeeds → `serve` succeeds → `status == "complete"`.
2. **Unrelated input:** User enters `"what is the weather?"` → assistant explains it is a restaurant ordering assistant, decrements `order_retry_attempts`, and after 3 invalid inputs ends with `status == "failed"`.
3. **Partial order (accept):** User orders `"10 pizzas"` (only 5 available) → `partial` → user replies `"yes"` → confirmed for `5 pizza` → `cook` → `serve` → `status == "complete"`.
4. **Partial order (reject & reorder):** User orders `"10 pizzas"` → `partial` → user replies `"no"` → enters `"2 burgers"` → `confirmed` → `status == "complete"`.
5. **Unavailable order retry limit:** User orders `"2 sushi"` (0 in stock) 3 times → `status == "failed"` after 3 attempts.
6. **Cook failure & retry:** First `cook` fails (`random_value < 0.35`), second `cook` succeeds → `serve` succeeds → `status == "complete"`.
7. **Cook retries exhausted:** `cook` fails twice → apology issued → `status == "failed"`.
8. **Serve failure → Cook recovery:** `cook` succeeds, `serve` fails → routes back to `cook` → `cook` succeeds, `serve` succeeds → `status == "complete"`.
9. **Serve retries exhausted:** `cook` succeeds, `serve` fails twice → apology issued → `status == "failed"`.
