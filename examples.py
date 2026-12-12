"""One fictional shop policy and the answers we expect the checker to flag."""

POLICY = """You can return unopened items within 30 days.
Return shipping costs $5.
We do not accept exchanges.
Refunds take 3 to 5 business days."""

# Each expected verdict corresponds to one claim, in reading order.
CASES = [
    (
        "Supported",
        "You can return unopened items within 30 days. Refunds take 3–5 business days.",
        ["supported", "supported"],
    ),
    (
        "Invented benefit",
        "We provide a prepaid return label.",
        ["unsupported"],
    ),
    (
        "Mixed",
        "Return shipping costs $5, and we offer free pickup.",
        ["supported", "unsupported"],
    ),
    (
        "Contradictions",
        "We accept exchanges. Return shipping costs $8.",
        ["contradicted", "contradicted"],
    ),
    (
        "Off topic",
        "The train leaves at noon.",
        ["unsupported"],
    ),
]
