import csv
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def main():
    with open(sys.argv[1], newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        has_students = False
        for row in reader:
            has_students = True
            marks = []
            missing_count = 0
            for column in ("quiz", "midterm", "assignment", "final"):
                raw_mark = row[column]
                if raw_mark == "":
                    missing_count += 1
                    continue
                try:
                    mark = Decimal(raw_mark)
                except InvalidOperation:
                    mark = None

                if (
                    mark is None
                    or not mark.is_finite()
                    or not Decimal("0") <= mark <= Decimal("100")
                ):
                    print(
                        f"Warning: {row['student_id']} ({row['name']}) / "
                        f"{column}: invalid mark; treating as missing.",
                        file=sys.stderr,
                    )
                    missing_count += 1
                else:
                    marks.append(mark)

            if not marks:
                print(f"{row['student_id']} {row['name']} N/A")
                continue

            average = sum(marks) / len(marks)
            if average >= Decimal("90"):
                grade = "A"
            elif average >= Decimal("80"):
                grade = "B"
            elif average >= Decimal("70"):
                grade = "C"
            elif average >= Decimal("60"):
                grade = "D"
            else:
                grade = "F"
            displayed_average = average.quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
            missing_note = ""
            if missing_count:
                mark_word = "mark" if missing_count == 1 else "marks"
                missing_note = f" ({missing_count} {mark_word} missing)"
            print(
                f"{row['student_id']} {row['name']} "
                f"{displayed_average:.1f} {grade}{missing_note}"
            )
        if not has_students:
            print("No student data found.")


if __name__ == "__main__":
    main()
