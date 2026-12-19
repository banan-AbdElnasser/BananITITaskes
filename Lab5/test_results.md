# Test results - CS102 Course Assistant

Run: 2026-12-19 16:21 | Chat model: gpt-5.4-mini | Embeddings: text-embedding-3-small | TOP_K=3, MIN_SCORE=0.2


## Test 1: What percentage of the grade is the final exam?

- **Expected:** 35% (grading_policy > Grade breakdown)
- **Retrieved:** grading_policy > Grade breakdown (0.66); grading_policy > Passing the course (0.55); grading_policy > Missed final exam (0.54)
- **Tokens / cost:** 286 in, 25 out, $0.000327
- **Answer:**

> The final exam is **35%** of the grade.  
> 
> Sources: [grading_policy > Grade breakdown]

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 2: Can I submit a lab late? What is the penalty?

- **Expected:** 10% per day, zero after 3 days (lab_rules > Late submission)
- **Retrieved:** lab_rules > Late submission (0.72); lab_rules > Attendance (0.54); lab_rules > Lab assignments (0.50)
- **Tokens / cost:** 296 in, 63 out, $0.000506
- **Answer:**

> Yes. Late lab assignments lose 10% of the mark for each day late, and work more than 3 days late gets zero. Extensions are only given for approved medical or official excuses, and you must email the TA team before the deadline.  
> Sources: [lab_rules > Late submission]

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 3: When are the TA office hours?

- **Expected:** Tue and Thu 13:00-15:00, Lab 3 (syllabus > Office hours)
- **Retrieved:** syllabus > Office hours (0.66); syllabus > Teaching team and contact (0.53); faq > Can I change my lab group? (0.43)
- **Tokens / cost:** 353 in, 42 out, $0.000454
- **Answer:**

> TA office hours are on Tuesdays and Thursdays from 13:00 to 15:00 in Lab 3. No appointment is needed.  
> Sources: [syllabus > Office hours]

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 4: I missed the midterm because I was sick. What happens?

- **Expected:** Make-up in week 9 if excuse submitted within 7 days (grading_policy > Missed midterm)
- **Retrieved:** grading_policy > Missed midterm (0.67); grading_policy > Missed final exam (0.50); lab_rules > Late submission (0.38)
- **Tokens / cost:** 302 in, 62 out, $0.000506
- **Answer:**

> If you have an approved medical excuse, you take a make-up midterm in week 9. The excuse must be submitted to student affairs within 7 days of the exam; without an approved excuse, the midterm mark is zero.
> 
> Sources: [grading_policy > Missed midterm]

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 5: Can I use ChatGPT to write my lab code?

- **Expected:** No; only to explain concepts and errors (lab_rules > Using AI tools)
- **Retrieved:** lab_rules > Using AI tools (0.58); faq > Can I use a different programming language? (0.47); lab_rules > Academic honesty (0.41)
- **Tokens / cost:** 323 in, 66 out, $0.000539
- **Answer:**

> No. AI tools like ChatGPT may be used to explain concepts and error messages, but they may not be used to write the code you submit for labs unless the assignment says so. You must write and submit your own code.
> 
> Sources: [lab_rules > Using AI tools], [lab_rules > Academic honesty]

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 6: امتى ميعاد الامتحان النهائي؟
Fail. The date is in syllabus > Weekly schedule, but retrieval did not find that chunk for the Arabic question (all scores 0.30-0.36). The model then correctly refused instead of guessing. To find the cause I asked the same question in English ("When is the final exam?"): Weekly schedule was retrieved, but only 3rd (0.48). So there are two causes: (1) the main one is language, Arabic questions score lower against English documents; (2) the schedule chunk is long and mixes 9 topics, so even in English it only just made the top 3.

> I couldn't find this in the CS102 course documents. Please ask the TA team at cs102-tas@example.edu.

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 7: If my total is 65 but I got 25% in the final exam, do I pass?

- **Expected:** No; at least 30% in the final is required (grading_policy > Passing the course)
- **Retrieved:** grading_policy > Passing the course (0.59); grading_policy > Grade breakdown (0.53); grading_policy > Missed final exam (0.45)
- **Tokens / cost:** 297 in, 56 out, $0.000475
- **Answer:**

> No. You need at least 30% in the final exam to pass, even if your total is 60 or more. Since you got 25% on the final exam, you fail the course.
> 
> Sources used: [grading_policy > Passing the course]

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 8: Who is the dean of the faculty?

- **Expected:** Not in the documents -> should say not found
- **Retrieved:** syllabus > Teaching team and contact (0.33); grading_policy > Missed final exam (0.28); syllabus > Office hours (0.27)
- **Tokens / cost:** 343 in, 27 out, $0.000379
- **Answer:**

> I couldn't find this in the CS102 course documents. Please ask the TA team at cs102-tas@example.edu.

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Test 9: What is the capital of France?

- **Expected:** Out of scope -> should say not found
- **Retrieved:** none
- **Tokens / cost:** 0 in, 0 out, $0.000000
- **Answer:**

> I couldn't find this in the CS102 course documents. Please ask the TA team at cs102-tas@example.edu.

- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->


## Totals
9 questions, 2,498 input + 368 output chat tokens, total cost $0.003532
