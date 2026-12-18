# Week 4 Lab: Student Grades Script

A small Python script, built with an AI coding agent from a written spec, that reads a CSV of student marks and prints each student's average and letter grade.

## Requirements
Python 3.11 or newer. No extra packages.

## How to run
```
python grades.py marks.csv
```

Test the edge cases:
```
python grades.py tests/empty.csv
python grades.py tests/header_only.csv
```

## Files
| File | What it is |
| --- | --- |
| `SPEC.md` | What the script must do, grade bands, edge cases and checks |
| `.github/copilot-instructions.md` | Rules for the coding agent |
| `marks.csv` | Synthetic data: 10 made-up students, 4 marks each (quiz, midterm, assignment, final) |
| `tests/` | Extra CSV files for the edge cases |
| `grades.py` | The script, built by the AI agent in small steps |
| `REVIEW.md` | My review of the code the agent wrote |

All data is synthetic. No real student records.
