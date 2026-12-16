r"""Bare king against mating material: the engine must be able to mate with king + bishop + knight against a bare king, the hardest basic ending (33 moves at most with best play), inside the fifty-move rule.
`games` random positions (fixed seed; the strong side alternates between White and Black, the strong side is to move, the weak king does not start next to a bishop or a knight, the position is legal and not over) are played by the engine
against itself, `go nodes N` per move (default 20000), Threads 1, no book, a fresh game (`ucinewgame`) each time. A game is converted when it ends in checkmate; a draw by the fifty-move rule, a threefold repetition or the loss of a piece is not.
Why: Kestrel 5.x and 6.0 scale every evaluation down as the halfmove clock grows (a rule that makes the engine avoid walking into the fifty-move rule); in a bare king ending that flattens the gradient that drives the weak king into a corner of the
right colour, and a repetition needed three occurrences before the engine counted it as a draw. 6.0 mated with bishop and knight in 56 % of 300 won positions (60,000 nodes per move; Stockfish 99 %), 6.0.1 in 96 %.
Kestrel 6.0.1 leaves the scale out and counts a repetition as a draw at its first recurrence in these endings only (a bare king against a queen, a rook, two bishops of both colours or bishop and knight).
usage: python bare_king_test.py <exe> [games=24] [nodes=20000] [seed=1] [minimum=20]
The last line is `bare_king_test: PASS (n of m converted)` or `bare_king_test: FAIL (...)`; the exit code is 0 either way, like the other scripts of this folder. Needs `pip install chess` (python-chess is the rules oracle)."""
import queue, random, subprocess, sys, threading, time

import chess

exe = sys.argv[1]
games = int(sys.argv[2]) if len(sys.argv) > 2 else 24
nodes = int(sys.argv[3]) if len(sys.argv) > 3 else 20000
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
minimum = int(sys.argv[5]) if len(sys.argv) > 5 else 20
p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
q = queue.Queue()


def pump():
    for line in p.stdout: q.put(line.rstrip("\r\n"))
    q.put(None)


threading.Thread(target=pump, daemon=True).start()


def send(s):
    p.stdin.write(s + "\n"); p.stdin.flush()


def until(prefix, timeout=60):
    """the lines up to and including the first one that starts with prefix; None on timeout or when the engine exited"""
    out = []; end = time.time() + timeout
    while time.time() < end:
        try: l = q.get(timeout=max(0.01, end - time.time()))
        except queue.Empty: return None
        if l is None: return None
        out.append(l)
        if l.startswith(prefix): return out
    return None


def start_position(rng, strong):
    """king + bishop + knight of `strong` against the bare king of the other side, `strong` to move; a theoretical win (the weak king cannot take a piece at once)"""
    while True:
        ks, b, n, kw = rng.sample(range(64), 4)
        if min(chess.square_distance(kw, s) for s in (ks, b, n)) < 2: continue
        board = chess.Board(None); board.turn = strong
        for sq, pt, col in ((ks, chess.KING, strong), (b, chess.BISHOP, strong), (n, chess.KNIGHT, strong), (kw, chess.KING, not strong)): board.set_piece_at(sq, chess.Piece(pt, col))
        if board.is_valid() and not board.is_game_over(): return board.fen()


send("uci"); assert until("uciok"), "no uciok"
send("setoption name Threads value 1"); send("setoption name Hash value 16"); send("setoption name Experience value false"); send("setoption name OwnBook value false"); send("isready"); assert until("readyok"), "no readyok"
rng = random.Random(seed); results = {"mate": 0, "fifty": 0, "repetition": 0, "other": 0}; problems = []; plies = []
for g in range(games):
    fen = start_position(rng, chess.WHITE if g % 2 == 0 else chess.BLACK)
    board = chess.Board(fen); moves = []; end = None
    send("ucinewgame"); send("isready"); assert until("readyok"), "no readyok"
    while end is None:
        if board.is_checkmate(): end = "mate"
        elif board.halfmove_clock >= 100: end = "fifty"
        elif board.is_repetition(3): end = "repetition"
        elif board.is_game_over() or board.is_insufficient_material(): end = "other"
        else:
            send("position fen %s%s" % (fen, (" moves " + " ".join(moves)) if moves else "")); send("go nodes %d" % nodes)
            lines = until("bestmove", 120)
            if lines is None: problems.append("game %d: no bestmove within 120 s after %d moves (%s)" % (g, len(moves), fen)); end = "other"; break
            t = lines[-1].split()
            try: mv = chess.Move.from_uci(t[1])
            except Exception: mv = None
            if mv is None or mv not in board.legal_moves:
                problems.append("game %d: illegal or missing move %r after %d moves (%s)" % (g, t[1:2], len(moves), fen)); end = "other"; break
            board.push(mv); moves.append(mv.uci())
    results[end] += 1; plies.append(len(moves))
    print("game %2d %s %-5s %-10s %3d plies  %s" % (g + 1, "W" if g % 2 == 0 else "B", "strong", end, len(moves), fen), flush=True)
send("quit")
try: p.wait(10)
except subprocess.TimeoutExpired: p.kill()
conv = results["mate"]
print("%d games from random won K+B+N against K positions, go nodes %d: mate %d, fifty-move rule %d, repetition %d, other %d; median %d plies" % (games, nodes, conv, results["fifty"], results["repetition"], results["other"], sorted(plies)[len(plies) // 2]))
for s in problems: print("PROBLEM " + s)
print("bare_king_test: PASS (%d of %d converted)" % (conv, games) if conv >= minimum and not problems else "bare_king_test: FAIL (%d of %d converted, minimum %d; %d problems)" % (conv, games, minimum, len(problems)))
