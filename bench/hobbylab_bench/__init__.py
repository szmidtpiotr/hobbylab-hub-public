"""HobbyLab Bench — the program at the bench PC (ADR-030 of HobbyLab Hub).

It connects to the hub by itself (one WebSocket, no open port on this PC),
tells the hub which devices are plugged in, runs the drivers the person chose
in the hub (camera, IC tester) and answers the hub's calls to them.
"""

__version__ = "0.7.0"
