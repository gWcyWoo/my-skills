# arch — back end

The rules of `/arch` that only the back end uses.

**Data structure (`backend`, `both`).** One part; more than about 15 rows → one part per table.
- A table `field | page label | change | current | proposed`, one row per field (`table.field`) that the change adds, removes or changes. *Page label* is the label that the page shows for the field, or "not shown"; the flows use this label. *Change* is one word: Add, Remove or Change. A field whose definition stays but whose meaning, writer or reader changes is Change, with "no change to the field" in proposed. Proposed gives the type, default, allowed values, index and, in a few words, what the field holds; how the field is written and used belongs to the flows. A new table gets one Add row for the table, then its fields.
- Then one line per relation between the touched tables ("one organization has many users, through `users.orgId`"), with the delete behavior when the change touches it; "these relations do not change" when none changes.
- Then *Boundary tests:* one line per added or changed field — the unit test cases at its limits, taken from its proposed definition: the type, present or absent, the default, the smallest and the largest value or length, each allowed value and one value outside them, unique, null ("`refunds.amount` (unit): `order-refund/BE-01` 0 rejected · `order-refund/BE-02` 0.01 accepted · …").

**Interface: boundary tests.** After the blocks of the interface part, one line per parameter, as in the data structure (back-end unit tests). An entry that is not an interface (a job, a webhook, a command) is not in the contract: its parameters get their boundary-test line at the stage where they enter.

**Back-end flows.** A *back-end flow* starts when an interface of the interface part is called or a trigger fires, and ends when the data is written and the answer is given; its stages are its entry points ("(interface: 申请退款)", "(job: nightly settlement)"); its steps are its logic nodes — check, read, decide, write, call out, answer; its result table shows records. The migration of current rows is the last flow of the back end. A step of the step list is one action on one added or changed field, or one decision that reads such a field.

**Back-end tests.** Every logic node — each step and each branch — has an integration test case, entered through the interface or trigger of its stage, with the data really written and read back (the example, turn 3, steps 1 and 3).

## Done when

- the data structure part has a row for every added, removed or changed field, with the change word and current vs proposed, and one line per relation between the touched tables;
- the data structure gives a page label for every field;
- every logic node (step and branch) has a "Test:" line with given / when / then in example values, and every added or changed field and every parameter has boundary tests;

## Anti-patterns

a back-end logic node or branch with no "Test:" line; an added field that no flow writes; a field's rule written in the data structure and again in a flow; the data structure and a flow in one turn; a field or a parameter with no boundary tests.

## Example turns

The back-end turns of the example in `SKILL.md` (`/arch -m=both`, 订单支持部分退款):

- 1/7 data structure: rows `refunds | 退款记录 | Add | none | new table, one row per refund`, `refunds.idempotency_key | not shown | Add | none | text, unique`, `orders.refunded_amount | 已退款 | Add | none | decimal, default 0, the sum of done refunds`; relation "one order has many refunds, through `refunds.order_id`"; boundary tests "`refunds.amount` (unit): `order-refund/BE-01` 0 rejected · `order-refund/BE-02` 0.01 accepted · `order-refund/BE-03` 70 accepted · `order-refund/BE-04` 70.01 rejected · `order-refund/BE-05` absent rejected", "`refunds.idempotency_key` (unit): `order-refund/BE-06` a second row with the same key rejected"; open point "several partial refunds per order?" (recommended: yes) → user: yes.
- 3/7 flow "a partial refund (back end)": scope "starts when 申请退款 is called, ends when the order query gives the new amounts; actors: the refund service, the payment gateway"; result table `order A | paid 100, 已退款 30 | 已退款 50`, `refund of 20 | none | one 退款记录, status done`. Stage "(interface: 申请退款)": 1. New. The refund service finds the 可退金额: paid 100 − 已退款 30 = 70. Code: `RefundService.create` reads `orders`. Test: `order-refund/BE-13`, integration — given order A paid 100 with 已退款 30, when 申请退款 is called with 20, then the answer has status done and 可退金额 50. Algorithm tests (unit), 可退金额: `order-refund/BE-14 | usual | paid 100, 已退款 30 | 70`, `order-refund/BE-15 | nothing refunded | paid 100, 已退款 0 | 100`, `order-refund/BE-16 | all refunded | paid 100, 已退款 100 | 0`. 1a. If the amount is more than 70: the answer is "amount too high", nothing is written, stop. Test: `order-refund/BE-17`, integration — the same order, called with 80, then AMOUNT_TOO_HIGH and no 退款记录. 2. The payment gateway returns 20 to the customer. Was: it returned the whole charge. Test: `order-refund/BE-18`, integration — the gateway, replaced at the boundary, receives 20. 2a. If the gateway fails: the 退款记录 has status failed, the order does not change, stop. Test: `order-refund/BE-19`, integration — the gateway fails, then GATEWAY_FAILED, one 退款记录 with status failed, 已退款 still 30. 3. New. Order A gets one 退款记录 of 20, status done, and 已退款 goes from 30 to 50. Code: a `refunds` row, `orders.refunded_amount`. Test: `order-refund/BE-20`, integration — after the call, reading order A gives one 退款记录 of 20 and 已退款 50; the same key again gives the first refund and no second row. Stage "(interface: read one order)": 4. The order query gives 已退款 and the 可退金额 of step 1. Was: it gave neither. Code: the order route. Test: `order-refund/BE-21`, integration — after step 3, reading order A gives 已退款 50 and 可退金额 50. Engineering decisions: step 3 in one transaction; the same key returns the first refund → user: correct.
- 4/7 flow "current orders before the deploy (back end)": 1. New. A script writes `refunded_amount` 0 to each order that has no value, before the deploy; it can run again. Test: `order-refund/BE-22`, integration — given one order with no value and one with 已退款 30, when the script runs two times, then the values are 0 and 30 → user: correct.
