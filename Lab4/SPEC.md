# SPEC: Student Grades Script

## What it does
`grades.py` reads a CSV file of student marks and prints, for each student, their average mark and letter grade.

- **Run:** `python grades.py marks.csv` (the file path is the only argument).
- **Input:** a header row `student_id,name,quiz,midterm,assignment,final`, then one row per student. Each mark is a number from 0 to 100.
- **Average:** the simple average of the four marks, all with equal weight.
- **Output:** one line per student, in file order: ID, name, average to 1 decimal place, letter grade. Example: `S001  Ahmed Hassan     91.3  A`
- **Rounding:** halves round up when printing (91.25 prints as 91.3, not 91.2).

## Grade bands
The grade uses the exact average, **not** the rounded one (89.5 is a B).

| Average | Grade |
| --- | --- |
| 90 and above | A |
| 80 to below 90 | B |
| 70 to below 80 | C |
| 60 to below 70 | D |
| below 60 | F |

## Edge cases
1. **Empty file** (no rows, or header only): print `No student data found.` and exit with no error trace.
2. **Missing mark** (empty cell): average only the marks that exist, and add a note, e.g. `(1 mark missing)`. If all marks are missing, print `N/A` instead of an average and grade.
3. **Mark above 100, below 0, or not a number:** do not use it. Print a warning naming the student and the column, then treat it as missing.

## Checks that show it works
| # | Command / input | Expected result |
| --- | --- | --- |
| 1 | `python grades.py marks.csv` | 10 lines. Ahmed 91.3 A, Mona 78.8 C, Youssef 65.8 D, Omar 53.8 F, Karim 83.8 B, Hassan 43.8 F |
| 2 | Boundaries | Nour 89.5 **B** (not A); Dina 80.0 **B** (not C) |
| 3 | Missing mark (Salma, midterm) | 76.0 C with a "1 mark missing" note. Not 57.0 F |
| 4 | Mark of 105 (Laila, assignment) | Warning for S008 / assignment, then 96.7 A. Not 98.8 |
| 5 | `python grades.py tests/empty.csv` and `tests/header_only.csv` | `No student data found.` and no traceback |

All data is synthetic. No real student records.
