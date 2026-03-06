import argparse
import chess
import chess.pgn
import chess.engine
import sys
import os
import glob
import time
import concurrent.futures
import statistics
import traceback

# --- CONFIGURATION ---
DEFAULT_TIME        = 1.0        
DEFAULT_TOLERANCE   = 2.5        
DEFAULT_TARGETS     = [60.0, 75.0, 90.0] 
VERIFY_ITERATIONS   = 3          
MAX_STD_DEV         = 5.0        
DEFAULT_CONCURRENCY = 2
DEFAULT_THREADS     = 1
DEFAULT_HASH        = 64
DEFAULT_MULTIPV     = 2          
SAFETY_BUFFER       = 0.05  

# --- HEURISTICS LOGIC ---
def get_material_score(board):
    values = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    w_score = sum(len(board.pieces(pt, chess.WHITE)) * val for pt, val in values.items())
    b_score = sum(len(board.pieces(pt, chess.BLACK)) * val for pt, val in values.items())
    return abs(w_score - b_score)

def check_fast_heuristics(board):
    if get_material_score(board) > 3.5: return False
    if len(board.piece_map()) < 8: return False
    if board.is_repetition(2): return False
    if board.legal_moves.count() < 20: return False
    return True

def check_deep_heuristics(info):
    if isinstance(info, list) and len(info) >= 2:
        try:
            s1 = info[0]["score"].relative.score(mate_score=10000)
            s2 = info[1]["score"].relative.score(mate_score=10000)
            if abs(s1 - s2) > 150: return False
        except: pass
    return True

def calculate_win_probability(wdl_object):
    if not wdl_object: return None
    w, d, l = wdl_object.wins, wdl_object.draws, wdl_object.losses
    total = w + d + l
    if total == 0: return None
    return (2 * w + d) / (2 * total) * 100.0

def get_wdl_safely(info, board):
    best_line = info[0] if isinstance(info, list) else info
    if "wdl" in best_line:
        try: return best_line["wdl"].relative(board.turn), "Raw"
        except: return best_line["wdl"].relative, "Raw"
    if "score" in best_line:
        score = best_line["score"].relative
        if not score.is_mate():
            try: return score.wdl(model="sf"), "Calc"
            except: return score.wdl, "Calc"
    return None, None

def verify_nugget_consistency(engine, board, time_limit, iterations, max_std, multipv_val):
    probs = []
    for _ in range(iterations):
        info = engine.analyse(board, chess.engine.Limit(time=time_limit), multipv=multipv_val)
        wdl, _ = get_wdl_safely(info, board)
        if wdl: probs.append(calculate_win_probability(wdl))

    if not probs: return False, "No WDL"
    
    avg_prob = statistics.mean(probs)
    std_dev = statistics.stdev(probs) if len(probs) > 1 else 0.0

    if std_dev > max_std:
        return False, f"High Volatility (StdDev: {std_dev:.1f})"
    return True, f"Stable (Avg: {avg_prob:.1f}%, StdDev: {std_dev:.1f})"

def analyze_game_worker(task_data):
    (payload, is_fen, game_index, engine_path, engine_options, 
     time_per_move, targets, tolerance) = task_data

    # Windows Asyncio Fix
    if sys.platform == 'win32':
        import asyncio
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        
    results = []
    max_prob = 0.0
    safe_time = max(0.01, time_per_move - SAFETY_BUFFER)
    
    analyzed_positions = 0
    total_positions = 0
    
    # Retry mechanism for engine stability
    max_retries = 2
    for attempt in range(max_retries):
        try:
            with chess.engine.SimpleEngine.popen_uci(engine_path) as engine:
                # Filtra le opzioni: invia solo quelle supportate dal motore corrente
                safe_options = {k: v for k, v in engine_options.items() if k in engine.options}
                engine.configure(safe_options)
                
                positions = []
                
                # 1. RECONSTRUCT BOARD
                try:
                    if is_fen:
                        board = chess.Board(payload)
                        positions = [(board, [], 1)]
                    else:
                        start_fen, move_list = payload
                        board = chess.Board(start_fen) if start_fen else chess.Board()
                        history = []
                        for uci_move in move_list:
                            try:
                                move = chess.Move.from_uci(uci_move)
                                if move in board.legal_moves:
                                    board.push(move)
                                    history.append(uci_move)
                                    positions.append((board.copy(), list(history), board.fullmove_number))
                            except ValueError: continue
                except Exception as e:
                    return [], 0.0, 0, 0, f"Board Setup Error: {e}"

                total_positions = len(positions)
                
                # PRINT START (Heartbeat)
                print(f"[Game #{game_index}] Started analysis ({total_positions} positions)...")

                # 2. ANALYZE
                for i, (board_state, hist, move_num) in enumerate(positions):
                    try:
                        # Periodic Update (Every 20 moves)
                        if i > 0 and i % 20 == 0:
                            print(f"[Game #{game_index}] ... analyzing move {i}/{total_positions}")

                        if not check_fast_heuristics(board_state): continue
                        
                        analyzed_positions += 1
                        info = engine.analyse(board_state, chess.engine.Limit(time=safe_time), multipv=DEFAULT_MULTIPV)
                        
                        if not check_deep_heuristics(info): continue

                        rel_wdl, source = get_wdl_safely(info, board_state)
                        if rel_wdl:
                            prob = calculate_win_probability(rel_wdl)
                            if prob is not None:
                                if prob > max_prob: max_prob = prob
                                matched_target = None
                                for t in targets:
                                    if (t - tolerance) <= prob <= (t + tolerance):
                                        matched_target = t
                                        break
                                
                                if matched_target:
                                    is_stable, status_msg = verify_nugget_consistency(
                                        engine, board_state, safe_time, VERIFY_ITERATIONS, MAX_STD_DEV, DEFAULT_MULTIPV
                                    )
                                    if is_stable:
                                        results.append({
                                            "fen": board_state.fen(),
                                            "history": hist,
                                            "prob": prob,
                                            "target_hit": matched_target,
                                            "stability": status_msg,
                                            "wdl": f"{rel_wdl.wins}-{rel_wdl.draws}-{rel_wdl.losses}"
                                        })
                    except Exception: continue
            
            return results, max_prob, analyzed_positions, total_positions, None

        except Exception as e:
            if attempt == max_retries - 1:
                full_error = traceback.format_exc()
                return results, max_prob, analyzed_positions, total_positions, f"Critical Engine Failure: {full_error}"
            else:
                time.sleep(1)
                continue

    return results, max_prob, analyzed_positions, total_positions, "Unknown Error"

def process_file_parallel(filepath, args):
    filename = os.path.basename(filepath)
    print(f"\n{'='*60}")
    print(f" PROCESSING: {filename}")
    print(f"{'='*60}")
    
    base_name = os.path.splitext(filename)[0]
    output_path = os.path.join(args.output_folder, f"{base_name}_results.txt")
    checkpoint_path = os.path.join(args.output_folder, "global_checkpoint.txt")
    
    global_completed = set()
    if os.path.exists(checkpoint_path):
        try:
            with open(checkpoint_path, "r") as f:
                for line in f:
                    if line.strip(): global_completed.add(line.strip())
        except Exception: pass

    games_payload = []
    skipped_count = 0
    try:
        with open(filepath, encoding="utf-8") as f:
            if filepath.lower().endswith(".fen"):
                for i, line in enumerate(f, 1):
                    unique_id = f"{filename}|{i}"
                    if line.strip():
                        if unique_id in global_completed: skipped_count += 1
                        else: games_payload.append((line.strip(), True, i))
            else:
                game_count = 0
                while True:
                    offset = f.tell()
                    if chess.pgn.read_headers(f) is None: break
                    f.seek(offset)
                    game = chess.pgn.read_game(f)
                    if game: 
                        game_count += 1
                        unique_id = f"{filename}|{game_count}"
                        if unique_id in global_completed: skipped_count += 1
                        else:
                            start_fen = game.headers.get("FEN", None)
                            moves = [m.uci() for m in game.mainline_moves()]
                            games_payload.append(((start_fen, moves), False, game_count))
    except Exception as e:
        print(f"Error reading file: {e}")
        return

    if skipped_count > 0: print(f"Skipping {skipped_count} analyzed games.")

    total_loaded = len(games_payload)
    if total_loaded == 0:
        print("All games analyzed!")
        return
    
    print(f"Queueing {total_loaded} games.")
    print(f"Targets: {args.targets} (+/- {args.tolerance}%)")
    
    engine_opts = {"Threads": args.threads, "Hash": args.hash, "UCI_ShowWDL": True}

    if not os.path.exists(output_path):
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(f"Source: {filename}\n")
            f.write(f"Targets: {args.targets} (+/- {args.tolerance}%)\n")
            f.write("-" * 50 + "\n")

    tasks = []
    for payload, is_fen, idx in games_payload:
        tasks.append((payload, is_fen, idx, args.engine, engine_opts, 
                      args.time, args.targets, args.tolerance))

    processed_count = 0
    matches_total = 0
    
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.concurrency) as executor:
        futures = {executor.submit(analyze_game_worker, t): t[2] for t in tasks}
        
        try:
            for future in concurrent.futures.as_completed(futures):
                game_idx = futures[future]
                try:
                    res, g_max, n_analyzed, n_total, err = future.result()
                    processed_count += 1
                    
                    with open(checkpoint_path, "a") as f:
                        f.write(f"{filename}|{game_idx}\n")

                    if err:
                        print(f"\n[Game #{game_idx}] FAILED: {err}")
                    
                    if res:
                        matches_total += len(res)
                        with open(output_path, "a", encoding="utf-8") as f:
                            for item in res:
                                f.write(f"\n[Game #{game_idx} | Hit: {item['target_hit']}% | {item['prob']:.1f}%]\n")
                                f.write(f"Status: {item['stability']}\n")
                                f.write(f"WDL: {item['wdl']}\n")
                                f.write(f"FEN: {item['fen']}\n")
                                f.write(f"History: {' '.join(item['history'])}\n")
                                f.write("-" * 30 + "\n")

                    percent = (processed_count / total_loaded) * 100
                    # Use standard print instead of \r to avoid overwriting the heartbeat logs
                    print(f"[Finished] Game #{game_idx} | Analyzed: {n_analyzed}/{n_total} | Nuggets: {len(res)} | Progress: {percent:.1f}%")

                except Exception as exc:
                    print(f"\nGame {game_idx} critical failure: {exc}")
        except KeyboardInterrupt:
            print("\n\n[HALTED] Ctrl+C detected! Stopping workers...")
            executor.shutdown(wait=False)
            sys.exit(0)

    print(f"\n\n[DONE] Matches: {matches_total}")

def main():
    parser = argparse.ArgumentParser()
    # Paths (REQUIRED)
    parser.add_argument("--folder", required=True)
    parser.add_argument("--output_folder", required=True)
    parser.add_argument("--engine", required=True)
    
    # Configuration
    parser.add_argument("--time", type=float, default=DEFAULT_TIME)
    parser.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE)
    parser.add_argument("--targets", nargs="+", type=float, default=DEFAULT_TARGETS)
    
    # Performance
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    parser.add_argument("--total_memory", type=int, default=8000) 
    
    # Filters
    parser.add_argument("--multipv", type=int, default=DEFAULT_MULTIPV)
    parser.add_argument("--verify_iter", type=int, default=VERIFY_ITERATIONS)
    parser.add_argument("--max_std_dev", type=float, default=MAX_STD_DEV)
    parser.add_argument("--safety_buffer", type=float, default=SAFETY_BUFFER)

    args = parser.parse_args()

    args.threads = 1 # Force 1 thread
    args.hash = max(16, args.total_memory // args.concurrency)

    if not os.path.exists(args.output_folder):
        print(f"Creating output folder: {args.output_folder}")
        os.makedirs(args.output_folder, exist_ok=True)
        
    if not os.path.isfile(args.engine):
        print(f"CRITICAL ERROR: Engine not found at {args.engine}")
        return

    files = glob.glob(os.path.join(args.folder, "*.pgn"))
    for filepath in files:
        process_file_parallel(filepath, args)

if __name__ == "__main__":
    main()