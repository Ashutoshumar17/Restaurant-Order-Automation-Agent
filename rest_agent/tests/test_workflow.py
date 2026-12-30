"""Unit tests for the Restaurant Order Automation Agent workflow."""

import unittest

from main import build_graph, extract_order, initial_state


def sequence_random(values: list[float]):
    """Return a deterministic random_value function from a list of floats."""
    iterator = iter(values)
    return lambda: next(iterator)


class TestOrderParser(unittest.TestCase):
    def test_parses_natural_language_phrases(self):
        order = extract_order("I want 2 pizzas and 1 coffee")
        self.assertIsNotNone(order)
        self.assertEqual(len(order), 2)
        self.assertEqual(order[0]["dish_name"], "pizza")
        self.assertEqual(order[0]["required_quantity"], 2)
        self.assertEqual(order[1]["dish_name"], "coffee")
        self.assertEqual(order[1]["required_quantity"], 1)

    def test_unrelated_input_returns_none(self):
        self.assertIsNone(extract_order("what is the weather today?"))


class TestRestaurantWorkflow(unittest.TestCase):
    def test_happy_path_confirmed_order(self):
        graph = build_graph(random_value=lambda: 0.9)
        result = graph.invoke(initial_state("2 pizzas and 1 coffee"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["final_result"], "Order completed.")

    def test_unrelated_input_fails_after_three_attempts(self):
        graph = build_graph(random_value=lambda: 0.9)
        state = initial_state("hello")
        for _ in range(3):
            state = graph.invoke(state)
            if state.get("status") == "failed":
                break
            state = {**state, "user_input": "tell me a joke"}
        self.assertEqual(state["status"], "failed")
        self.assertEqual(state["order_retry_attempts"], 0)

    def test_partial_order_accept(self):
        graph = build_graph(random_value=lambda: 0.9)
        state = graph.invoke(initial_state("10 pizzas"))
        self.assertEqual(state["status"], "partial")
        self.assertTrue(state["awaiting_user"])

        state = graph.invoke({**state, "user_input": "yes"})
        self.assertEqual(state["status"], "complete")
        self.assertEqual(state["order"][0]["required_quantity"], 5)

    def test_partial_order_reject_and_reorder(self):
        graph = build_graph(random_value=lambda: 0.9)
        state = graph.invoke(initial_state("10 pizzas"))
        self.assertEqual(state["status"], "partial")

        state = graph.invoke({**state, "user_input": "no"})
        self.assertEqual(state["status"], "new_order")
        self.assertTrue(state["awaiting_user"])

        state = graph.invoke({**state, "user_input": "2 burgers"})
        self.assertEqual(state["status"], "complete")

    def test_unavailable_order_fails_after_three_attempts(self):
        graph = build_graph(random_value=lambda: 0.9)
        state = graph.invoke(initial_state("2 sushi"))
        self.assertEqual(state["status"], "unavailable")

        state = graph.invoke({**state, "user_input": "1 sushi"})
        self.assertEqual(state["status"], "unavailable")

        state = graph.invoke({**state, "user_input": "3 sushi"})
        self.assertEqual(state["status"], "failed")

    def test_cook_fails_once_then_succeeds(self):
        # 0.1 -> cook fails (<0.35), 0.9 -> cook succeeds, 0.9 -> serve succeeds
        graph = build_graph(random_value=sequence_random([0.1, 0.9, 0.9]))
        result = graph.invoke(initial_state("2 pizzas"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["cook_retry_attempts"], 1)

    def test_cook_retries_exhausted(self):
        graph = build_graph(random_value=lambda: 0.1)
        result = graph.invoke(initial_state("2 pizzas"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["cook_retry_attempts"], 0)

    def test_serve_failure_recovers_via_cook(self):
        # 0.9 -> cook succeeds, 0.1 -> serve fails, 0.9 -> re-cook succeeds, 0.9 -> serve succeeds
        graph = build_graph(random_value=sequence_random([0.9, 0.1, 0.9, 0.9]))
        result = graph.invoke(initial_state("2 pizzas"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["serve_retry_attempts"], 1)

    def test_serve_retries_exhausted(self):
        # cook=0.9 (ok), serve=0.1 (fail 1), re-cook=0.9 (ok), serve=0.1 (fail 2 -> failed)
        graph = build_graph(random_value=sequence_random([0.9, 0.1, 0.9, 0.1]))
        result = graph.invoke(initial_state("2 pizzas"))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["serve_retry_attempts"], 0)


if __name__ == "__main__":
    unittest.main()
