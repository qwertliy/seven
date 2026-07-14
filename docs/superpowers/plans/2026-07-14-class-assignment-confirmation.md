# Class Assignment Confirmation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a new “待确认管理” tab to class assignment management so head teachers can confirm assigned records in batch before they move into the assigned list.

**Architecture:** Keep the existing class-assignment page as one shared workflow and introduce a third record state for confirmation. The backend will expose a list scope and a batch-confirm action for the new state, while the frontend will add the new tab, filters, and batch confirm action without creating a new menu entry.

**Tech Stack:** React + TypeScript + Ant Design, FastAPI-style admin router, SQLAlchemy ORM, existing audit-log and permission patterns.

---

### Task 1: Lock the state model with regression tests

**Files:**
- Modify: `backend/tests/test_education_class_assignment.py`
- Test: `backend/tests/test_education_class_assignment.py`

- [ ] **Step 1: Write the failing test**

```python
from app.models.booking import EducationClassAssignmentRecord


def test_list_pending_confirm_class_assignments_filters_pending_confirm_state() -> None:
    """Verify the new pending-confirm tab only returns records waiting for confirmation."""
    ...


def test_batch_confirm_class_assignments_moves_records_to_assigned_state() -> None:
    """Verify batch confirmation promotes records from pending-confirm to assigned."""
    ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/pytest tests/test_education_class_assignment.py -k "pending_confirm or batch_confirm" -v`
Expected: FAIL because the pending-confirm filter and confirm action do not exist yet.

- [ ] **Step 3: Write minimal implementation**

No production code yet; keep this step for after the test fails so the new behavior is driven by the tests.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/pytest tests/test_education_class_assignment.py -k "pending_confirm or batch_confirm" -v`
Expected: PASS after backend service and route changes land.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_education_class_assignment.py
git commit -m "test: cover class assignment confirmation flow"
```

### Task 2: Add backend pending-confirm scope and batch-confirm endpoint

**Files:**
- Modify: `backend/app/models/booking.py`
- Modify: `backend/app/services/booking.py`
- Modify: `backend/app/api/admin/booking.py`
- Modify: `backend/app/db/comments.py`
- Modify: `backend/app/services/bootstrap.py`
- Modify: `backend/app/components/auth?` no new menu item is needed; keep the existing route permission only if the new action needs a separate code
- Test: `backend/tests/test_education_class_assignment.py`

- [ ] **Step 1: Write the failing test**

```python
# extend the Task 1 tests to call the real service helper and route payload shape
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/pytest tests/test_education_class_assignment.py -k "pending_confirm or batch_confirm" -v`
Expected: FAIL until the service can return the new scope and confirm records.

- [ ] **Step 3: Write minimal implementation**

Add a dedicated record status for waiting confirmation, teach `list_class_assignment_records()` to map `assignment_scope == "PENDING_CONFIRM"`, add a batch-confirm service that sets the records to the assigned state, writes audit content, and records the operator/handled time.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/pytest tests/test_education_class_assignment.py -k "pending_confirm or batch_confirm" -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/booking.py backend/app/services/booking.py backend/app/api/admin/booking.py backend/app/db/comments.py backend/app/services/bootstrap.py backend/tests/test_education_class_assignment.py
git commit -m "feat: add class assignment confirmation flow"
```

### Task 3: Update the class-assignment page UI

**Files:**
- Modify: `frontend/src/pages/education/ClassAssignmentPage/index.tsx`
- Modify: `frontend/src/api/educationClasses.ts`
- Test: `frontend/src/pages/education/ClassAssignmentPage/index.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
// Add/extend a focused UI test or a component-level smoke check if the repo already has one for this page.
// The page should render three tabs and show a batch confirm action in the pending-confirm tab.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npm run typecheck -- --pretty false`
Expected: FAIL until the new tab key, API method, and action handlers are wired up.

- [ ] **Step 3: Write minimal implementation**

Add the third tab, reuse the existing filter panel, add a batch confirm button, and route the new tab to the new `PENDING_CONFIRM` scope.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npm run typecheck -- --pretty false`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/education/ClassAssignmentPage/index.tsx frontend/src/api/educationClasses.ts
git commit -m "feat: add pending confirm tab to class assignments"
```

### Task 4: Restart and verify the local services

**Files:**
- None

- [ ] **Step 1: Restart backend and frontend using the local startup docs**

Run the repo's documented startup commands without changing ports or config.

- [ ] **Step 2: Verify the page and API behavior**

Open the class assignment page, confirm the new tab is visible, confirm batch confirmation works, and verify the assigned list receives the confirmed records.

- [ ] **Step 3: Commit**

```bash
git status --short
```

