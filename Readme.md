Here is the completely updated `README.md`.

I have formatted this response specifically to ensure it does **not** break the chat window. The code blocks inside the README text below use **indentation** instead of backticks, so you can copy the entire block safely.

---

# PepiteMiner: Chess Nugget Miner (v2.0 - Interactive)

**PepiteMiner** is a specialized research tool designed to mine "Nuggets" (strategically unbalanced chess positions) from large PGN databases.

It uses a **Multi-Target Probability Mining** approach combined with strict **Strategic Heuristics** and **Stability Verification** to find positions where the win probability is high, but the position is not "tactically trivial" or "dead drawn."

**New in v2.0:**

* **Interactive Mode:** Real-time heartbeat logs (`Analyzing move 20/80...`) so you know the miner is working.
* **Windows Stability Fix:** Uses `ProactorEventLoop` to prevent engine crashes on Windows.
* **Robust Parsing:** Extracts moves in the main process to prevent worker failures.

---

## 1. Prerequisites

### Software

* **Python 3.8+**
* **Stockfish 15/16** (or any UCI engine that supports `UCI_ShowWDL`).

### Libraries

Open your terminal/command prompt and run:

```
pip install python-chess

```

---

## 2. Setup

1. **Script:** Save the Python code as `PepiteFinder.py`.
2. **Engine:** Download Stockfish and note the path to the `.exe`.
3. **Data:** Put your `.pgn` files in a specific folder.

---

## 3. Usage (Batch File)

The recommended way to run PepiteMiner is using a `.bat` file. This allows you to easily tweak parameters without editing the Python code.

Create a file named `run_PepiteMiner.bat` and paste the following. **Update the paths to match your PC.**

```
@echo off

:: --- CONFIGURATION ---
:: CONCURRENCY: Number of parallel engines to run.
:: TOTAL_MEMORY: Total RAM (in MB) to share between engines.
:: Note: Threads are fixed to 1 per engine for maximum mining efficiency.

python PepiteFinder.py ^
  --engine "C:\Path\To\stockfish.exe" ^
  --folder "C:\Path\To\PGN_Folder" ^
  --output_folder "C:\Path\To\Output" ^
  --time 1.0 ^
  --targets 60 75 90 ^
  --tolerance 2.5 ^
  --concurrency 4 ^
  --total_memory 8000 ^
  --multipv 2 ^
  --verify_iter 3 ^
  --max_std_dev 5.0 ^
  --safety_buffer 0.05

pause

```

---

## 4. Parameters Reference

### Required Arguments

* `--folder`: Path to the folder containing `.pgn` or `.fen` files.
* `--output_folder`: Where results and the `global_checkpoint.txt` will be saved.
* `--engine`: Full path to the chess engine executable.

### Performance Tuning

* `--concurrency`: The number of parallel worker processes.
* *Recommendation:* Set this to `Physical Cores - 2` (leave some room for OS).


* `--total_memory`: The total RAM (in MB) you want to dedicate to the miner.
* *Logic:* The script calculates `Hash = total_memory / concurrency`.
* *Example:* 8000MB / 4 Workers = 2000MB Hash per engine.


* `--threads`: **Fixed to 1**.
* *Why?* For mining millions of positions, running 10 engines on 1 core each is significantly faster than running 1 engine on 10 cores.



### Analysis Settings

* `--time`: Thinking time per move (seconds).
* *Recommendation:* `1.0` to `3.0` seconds. Low time (<0.5s) results in "Fake Nuggets" (engine hallucinations).


* `--targets`: Win probability percentages to search for (e.g., `60 75 90`).
* `--tolerance`: The margin of error for a target hit (e.g., `2.5`).
* *Example:* Target 75 +/- 2.5 matches any position between 72.5% and 77.5%.



### Filters & Stability

* `--multipv`: Number of lines to calculate. Used for the **Tactical Complexity Heuristic**.
* `--verify_iter`: If a nugget is found, how many times to re-analyze it to prove it's not a fluke.
* `--max_std_dev`: The maximum allowed Standard Deviation in win probability during verification.
* *Default:* `5.0`. If the engine evaluation swings wildly, the position is discarded.



---

## 5. Troubleshooting "Engine Crashes"

If you see `[Game #X] FAILED: Engine Crash`, check the following:

1. **Memory:** Did you set `--total_memory` too high? If your PC has 16GB RAM, do not set `--total_memory 16000`. Windows needs RAM too. Set it to `12000` or `10000`.
2. **Concurrency:** Are you running too many workers? If your mouse lags, lower `--concurrency`.
3. **Engine Path:** Ensure the path in the batch file is correct and points to a valid `.exe`.

**Note on Windows:** This script includes a specific fix (`WindowsProactorEventLoopPolicy`) to allow Python to communicate with Stockfish subprocesses without crashing.

---

## 6. Output Format

Results are saved in `[Filename]_results.txt`.

```
[Game #42 | Hit: 75.0% | Prob: 74.8%]
Status: Stable (Avg: 74.8%, StdDev: 0.2)
WDL: 497-503-0
FEN: r2r4/pp1nkpp1/2bNpn1p/7q/2BQPP1B/2P5/P5PP/3RK2R w K - 2 17
History: d2d4 g8f6 c2c4 e6 ...

```

* **Hit:** The target category found.
* **Prob:** The exact win probability calculated.
* **Status:** Proof that the engine evaluation is stable and reliable.
* **WDL:** The raw Wins-Draws-Losses stats from the engine.
* **FEN:** The position string (copy-paste this into a chess GUI).