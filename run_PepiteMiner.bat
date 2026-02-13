@echo off

python PepiteFinder.py ^
  --engine "C:\Users\dfale\OneDrive - Universita' degli Studi di Roma Tor Vergata\JavaWorkspaces\API\ChessEngines\stockfish-windows-x86-64-avx2.exe" ^
  --folder "C:\Users\dfale\OneDrive - Universita' degli Studi di Roma Tor Vergata\JavaWorkspaces\Datasets\Chess\PGN" ^
  --output_folder "C:\Users\dfale\OneDrive - Universita' degli Studi di Roma Tor Vergata\PythonWorkspace\PepiteFinder\Output" ^
  --time 60.0 ^
  --targets 60 75 90 ^
  --tolerance 2.5 ^
  --concurrency 6 ^
  --total_memory 32000 ^
  --multipv 2 ^
  --verify_iter 3 ^
  --max_std_dev 5.0 ^
  --safety_buffer 0.05

pause