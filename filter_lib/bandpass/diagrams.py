"""ASCII topology diagram for Top-C (series capacitive) coupled bandpass filters."""


def format_top_c_diagram(
    n: int, tees: frozenset[int] = frozenset(), tapped: tuple[bool, bool] = (False, False)
) -> str:
    """Format Top-C (series coupling) topology diagram as string.

    Shows the series end-coupling capacitors (Ce_in/Ce_out) that realize the
    external Q at source and load, n tanks, and n-1 inter-resonator coupling
    capacitors on the main line. Each tank is a parallel LC circuit to ground.
    A coupler built as a capacitor T (its number in ``tees``: 1 for Cs12) is drawn
    as two series arms with a capacitor from their junction to ground. A tapped end
    (``tapped``: input, output) connects its port to a tap with a capacitor to ground
    (Ce_in2, Ce_out2) and a capacitor to the end tank (Ce_in1, Ce_out1).

    Args:
        n: Number of resonators
        tees: The couplers built as capacitor Ts (1 for Cs12, 2 for Cs23, ...)
        tapped: Whether the input and the output end is tapped

    Returns:
        Multi-line string with the topology diagram.
    """
    tap_in, tap_out = tapped
    n_coupling = n - 1
    # Layout constants are tied to the main_line template below: each repeated
    # coupling segment "──────┤├──────┬" is 15 chars wide, and the first tank
    # branch "┬" sits at the end of the input prefix (index 11 of "  IN ──┤├──┬").
    # Changing the template requires re-deriving both offsets.
    seg_w = 15

    # Main line: end caps couple the source and load into the end tanks
    # A T's segment has its junction (the shunt's top) midway between the tanks. A tapped
    # end has its tap (the top of its part to ground) between the port and its series part,
    # which moves the first tank three places right.
    prefix = "  IN ──┬──┤├──┬" if tap_in else "  IN ──┤├──┬"
    main_line = (
        prefix
        + "".join(
            "─┤├───┬──┤├───┬" if i + 1 in tees else "──────┤├──────┬" for i in range(n_coupling)
        )
        + ("──┤├──┬── OUT" if tap_out else "──┤├── OUT")
    )
    first_tank = len(prefix) - 1
    tank_pos = [first_tank + i * seg_w for i in range(n)]
    line_len = len(main_line)
    # The taps: three places right of the port's wire start at the input, and the mirror
    # image at the output.
    taps = [index for index, on in ((7, tap_in), (line_len - 7, tap_out)) if on]

    # Coupling capacitor labels above main line
    label_chars = [" "] * line_len
    for i in range(n_coupling):
        mid = (tank_pos[i] + tank_pos[i + 1]) // 2
        label = f"Cs{i + 1}{i + 2}"
        start = mid - len(label) // 2
        for j, ch in enumerate(label):
            label_chars[start + j] = ch
    # The labels sit over the "┤├" end-cap symbols, a fixed distance from each end of the
    # template regardless of resonator count (8, or 11 past a tap).
    for label, mid in (
        ("Ce_in1" if tap_in else "Ce_in", 11 if tap_in else 8),
        ("Ce_out1" if tap_out else "Ce_out", line_len - (11 if tap_out else 8)),
    ):
        start = mid - len(label) // 2
        for j, ch in enumerate(label):
            label_chars[start + j] = ch
    label_line = "".join(label_chars)

    junctions = [(tank_pos[i] + tank_pos[i + 1]) // 2 for i in range(n_coupling) if i + 1 in tees]
    junctions += taps

    def build_line(elements: list[str], shunt: str = "") -> str:
        chars = [" "] * line_len
        placed = list(zip(tank_pos, elements))
        placed += [(pos, shunt) for pos in junctions] if shunt else []
        for pos, elem in placed:
            start = pos - len(elem) // 2
            for j, ch in enumerate(elem):
                chars[start + j] = ch
        return "".join(chars)

    def with_tap_labels(line: str) -> str:
        """Name a tap's part to ground beside its symbol (Ce_in2 left, Ce_out2 right)."""
        if tap_in:
            line = "Ce_in2" + line[6:]
        if tap_out:
            line = line[: line_len - 4] + "Ce_out2"
        return line

    vert_line = build_line(["   │   "] * n, "│")
    tank_top = build_line(["┌──┴──┐"] * n, "│")
    tank_r1 = build_line(["│     │"] * n, "─┴─")
    tank_r2 = with_tap_labels(build_line([f"Cp{i + 1:<2} L{i + 1}" for i in range(n)], "─┬─"))
    tank_r3 = build_line(["│     │"] * n, "│")
    tank_bot = build_line(["└──┬──┘"] * n, "│")
    gnd_wire = build_line(["   │   "] * n, "│")
    gnd_sym = build_line(["  GND  "] * n, "GND")

    return "\n".join(
        [
            label_line,
            main_line,
            vert_line,
            tank_top,
            tank_r1,
            tank_r2,
            tank_r3,
            tank_bot,
            gnd_wire,
            gnd_sym,
        ]
    )
