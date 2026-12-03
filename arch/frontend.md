# arch — front end

The rules of `/arch` that only the front end uses.

**Interface requirements (`frontend`).** Every interface that the pages of the change use. Read the current back end first. An interface that exists and fits — in the code, or in a confirmed interface design of `.tech/arch/<slug>.md` — is "No change.". One that does not exist or does not fit is a "Needed from the back end:" block (see "Interface" in `SKILL.md`). When `.tech/arch/<slug>.md` holds a confirmed interface design, this part is still shown: each interface that the pages use is checked against it. A need that it does not meet is the part's open point.

**Interface: shape tests.** After the blocks of the interface part, one line per interface — the front-end unit test cases that hold its data shape: the full response, each field that may be absent or empty, the empty list, each allowed value, each error case. An interface that the front end only uses and the change does not alter is listed with "No change." and its shape tests, read from the code.

**Components (`frontend`, `both`).** One part: how the pages of the change are split into components, and what is reused.
- Read first what the project has: its shared components, and the components of two or three pages of the same kind, with evidence. Reuse comes before anything new.
- A table `component | where (page, area) | change | what it shows and what the user does on it | data in, events out`, one row per component that the change adds or changes, and per reused component that the reader needs to follow the split. *Change* is one word: Reuse, Change or New.
- Split where a part repeats, where a part has its own state or its own loading, or where a part is used in a second place. Do not split a part that is used one time and has no state of its own. A component goes to the shared place of the project only when two places use it now, never for a later use.
- A component draws and reports events. It holds no business logic: that belongs to a hook.
- Then *UI points:* per component, one line per point. One point is one state of one element that depends on the data or on a condition: shown or hidden, enabled or disabled, which variant, the value or the text that comes from the data, the empty, the loading and the error state. Each point is one unit test case on the component alone, with its data given directly (the example, turn 5). The look — layout, color, spacing, fixed wording — is not a point: it is compared with the prototype on the real page (the acceptance file).

**Hooks (`frontend`, `both`).** One part: the smallest abstraction of the front-end business logic. The rules are for React / Next, the stack in use; on another stack, use its own unit for the same job, by the project's convention.
- States that change together — one action sets them together, or one rule keeps them consistent (the waiting state and the error of one submit) — go into one custom hook with the logic that changes them.
- An interaction logic that stands alone — it shares no state with another hook and does not depend on what a component draws: a search with its paging, a poll, the validation of a form, a sequence of steps — goes into its own hook.
- An interface is called from a hook, or from the layer that the base architecture gives; never from an event handler inside a component.
- No hook for a single state that one component uses alone and that no logic changes; no hook for a later use; a current hook is reused before a new one is made.
- A table `hook | change | state it holds | actions it gives | interface it calls | used by`; *change* is Reuse, Change or New. A state that stays in a component is one line under the table, with its reason.
- A hook has no test line of its own: the interaction flows test it through the page. An important algorithm inside a hook gets its algorithm tests, as in the flows.

**Front-end flows.** A *front-end flow* starts when the user opens or acts on a page and ends at what the page shows; its stages are pages; its steps are its interaction nodes — each click, each query (a load, a search, a filter, a page turn), each jump — and what the page shows for each response and each error of the contract; its result table shows pages; its "Code:" lines name the component and the hook. A step of the step list is one interaction node of one page.

**Front-end tests.** Every click, every query and every jump has an integration test case on the page, with the back end replaced at the contract: given the page state and a response of the contract, when the user acts, then the request that is sent, what the page shows and where it goes. A UI point and a flow test can look at the same element, and both are listed: the UI point proves that the component draws the state from its data; the flow test proves that the action and the response of the contract lead to that state on the page. A part of a page with no click, query, jump or response behind it gets no "Test:" line.

## Done when

- every component row says Reuse, Change or New, and a current component or hook was reused where it fits; states that change together and stand-alone interaction logic are in custom hooks; no component holds business logic, and no interface is called outside the layer that the base architecture gives;
- in `frontend`, every interface says "No change." or "Needed from the back end:";
- every click, query and jump has a "Test:" line with given / when / then in example values, every interface that the pages use has shape tests, and every component has its UI points, one unit test each;

## Anti-patterns

a click, a query or a jump with no "Test:" line; a test for layout, color, spacing or fixed wording; a UI point with no unit test, or two points in one test; a new component where a current one fits; a shared component that one place uses; business logic inside a component; an interface called from an event handler of a component; states that change together left as separate states of a component; a hook for one state that no logic changes, or for a later use; an interface requirement not marked "No change." or "Needed from the back end:"; an interface with no shape tests.

## Remember

P1 — Front end: reuse before new; a component draws and reports events; states that change together, and interaction logic that stands alone, go into custom hooks — and no hook for a single state that no logic changes, or for a later use.

## Example turns

The front-end turns of the example in `SKILL.md` (`/arch -m=both`, 订单支持部分退款):

- 5/7 components: read first "the admin pages share `AmountInput` and `DataTable`", with evidence; rows `RefundForm | order page, 退款 area | New | the admin enters 退款金额 and clicks 退款; it shows the 可退金额 and the error | in: refundable amount, waiting, error; out: submit(amount)`, `AmountInput | inside RefundForm | Reuse | a money field | no change`, `RefundList | order page, 退款记录 area | New | one row per refund | in: refunds`; UI points "`RefundForm`: `order-refund/UI-06` 退款 cannot be clicked while 退款金额 is empty · `order-refund/UI-07` 退款 cannot be clicked while waiting · `order-refund/UI-08` the 可退金额 line shows 70 when the refundable amount is 70 · `order-refund/UI-09` "amount too high" shows under the field when the error is AMOUNT_TOO_HIGH", "`RefundList`: `order-refund/UI-10` one row per refund with its amount and status · `order-refund/UI-11` the empty text shows when there is no refund" → user: correct.
- 6/7 hooks: rows `useOrderRefund | New | waiting, the error, the key of the request that is sent | submit(amount): sends 申请退款 one time while waiting, then loads the order again | 申请退款 | RefundForm`, `useOrder | Reuse | the order and its loading state | load, reload | the order query | the order page`; stays in the component "the 退款金额 text: one state, used by `RefundForm` alone, no logic changes it" → user: correct.
- 7/7 flow "a partial refund (front end)": scope "starts when the admin opens order A, ends when the order page shows the new amounts"; result table `order page of A | 已退款 30, 可退金额 70 | 已退款 50, 可退金额 50, one row in 退款记录`. Stage "The admin asks for a refund (order page)": 1. New. The page loads order A and shows 已退款 30 and 可退金额 70. Code: `useOrder`, the order query. Test: `order-refund/IX-01`, integration — given the order response of the contract, when the page opens, then both amounts show. 2. New. The admin enters 退款金额 20 and clicks 退款; the page sends 申请退款 with 20 and a new key, and 退款 cannot be clicked again while the page waits. Code: `RefundForm`, `useOrderRefund.submit`. Test: `order-refund/IX-02`, integration — when 退款 is clicked two times fast, then one request with amount 20 is sent. 2a. If the answer is AMOUNT_TOO_HIGH: "amount too high" shows under the field and the amounts do not change. Test: `order-refund/IX-03`, integration — given that answer, then the message shows and 已退款 is still 30. 2b. If the answer is GATEWAY_FAILED: "the refund failed, try again" shows, the amounts do not change, and 退款 can be clicked again. Test: `order-refund/IX-04`, integration — given that answer, then the message shows and 退款 can be clicked. 3. New. On status done the page shows 已退款 50, 可退金额 50 and the new row. Test: `order-refund/IX-05`, integration — given the done response, then the three values show. No "Test:" line for how the row looks → user: correct.
