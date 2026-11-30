"""ASCII topology diagram for Top-C (series capacitive) coupled bandpass filters."""


def format_top_c_diagram(n: int, tees: frozenset[int] = frozenset()) -> str:
    """Format Top-C (series coupling) topology diagram as string.

    Shows the series end-coupling capacitors (Ce_in/Ce_out) that realize the
    external Q at source and load, n tanks, and n-1 inter-resonator coupling
    capacitors on the main line. Each tank is a parallel LC circuit to ground.
    A coupler built as a capacitor T (its number in ``tees``: 1 for Cs12) is drawn
    as two series arms with a capacitor from their junction to ground.

    Args:
        n: Number of resonators
        tees: The couplers built as capacitor Ts (1 for Cs12, 2 for Cs23, ...)

    Returns:
        Multi-line string with the topology diagram.
    """
    n_coupling = n - 1
    # Layout constants are tied to the main_line template below: each repeated
    # coupling segment "──────┤├──────┬" is 15 chars wide, and the first tank
    # branch "┬" sits at index 11 of the "  IN ──┤├──┬" prefix. Changing the
    # template requires re-deriving both offsets.
    seg_w = 15

    # Main line: end caps couple the source and load into the end tanks
    # A T's segment has its junction (the shunt's top) midway between the tanks.
    main_line = (
        "  IN ──┤├──┬"
        + "".join(
            "─┤├───┬──┤├───┬" if i + 1 in tees else "──────┤├──────┬" for i in range(n_coupling)
        )
        + "──┤├── OUT"
    )
    tank_pos = [11 + i * seg_w for i in range(n)]
    line_len = len(main_line)

    # Coupling capacitor labels above main line
    label_chars = [" "] * line_len
    for i in range(n_coupling):
        mid = (tank_pos[i] + tank_pos[i + 1]) // 2
        label = f"Cs{i + 1}{i + 2}"
        start = mid - len(label) // 2
        for j, ch in enumerate(label):
            label_chars[start + j] = ch
    # 8 centers the label over the "┤├" end-cap symbols, which sit a fixed
    # distance from each end of the template regardless of resonator count.
    for label, mid in (("Ce_in", 8), ("Ce_out", line_len - 8)):
        start = mid - len(label) // 2
        for j, ch in enumerate(label):
            label_chars[start + j] = ch
    label_line = "".join(label_chars)

    junctions = [(tank_pos[i] + tank_pos[i + 1]) // 2 for i in range(n_coupling) if i + 1 in tees]

    def build_line(elements: list[str], shunt: str = "") -> str:
        chars = [" "] * line_len
        placed = list(zip(tank_pos, elements))
        placed += [(pos, shunt) for pos in junctions] if shunt else []
        for pos, elem in placed:
            start = pos - len(elem) // 2
            for j, ch in enumerate(elem):
                chars[start + j] = ch
        return "".join(chars)

    vert_line = build_line(["   │   "] * n, "│")
    tank_top = build_line(["┌──┴──┐"] * n, "│")
    tank_r1 = build_line(["│     │"] * n, "─┴─")
    tank_r2 = build_line([f"Cp{i + 1:<2} L{i + 1}" for i in range(n)], "─┬─")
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
