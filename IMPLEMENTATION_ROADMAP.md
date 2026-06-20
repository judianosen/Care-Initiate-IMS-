# Procurement Workflow Redesign - Implementation Roadmap

## Current Schema Status ✓
All necessary tables exist:
- procurement_requests (has approval_status, approver tracking)
- procurement_request_approvals (tracks multi-level approvals)
- quotations, rfqs, purchase_orders (foundation for bid flow)

## Phase 1: Foundation (Critical - Do First)
**Duration: 2-3 hours**

### 1.1 Update Status Enums
Add missing statuses to constraint:
- `RFQ Sent` (after ED approval, before vendors respond)
- `Bid Analysis` (vendors replies received, under analysis)
- `Bid Authorized` (post-analysis authorization complete)
- `Contract Ready` (ready for PO creation)
- `PO Signed` (ED signed)
- `Awaiting Delivery` (post-delivery documents)
- `Completed` (final)

### 1.2 Create New Tables
```sql
-- Bid Analysis Approvals (Head of Program, Logistics, Finance)
CREATE TABLE bid_analysis_approvals (
  id, procurement_request_id, approver_role, status, approval_date, comments, etc.
)

-- Document Uploads (Delivery Note, Completion Note, Invoice)
CREATE TABLE procurement_documents (
  id, po_id, document_type, file_path, uploaded_at, etc.
)

-- Payment Schedule Details (for PV breakdown)
CREATE TABLE po_payment_schedule (
  id, po_id, payment_order, amount, due_date, etc.
)
```

### 1.3 Update Main Routes
- Modify `create_procurement_request` to set status='Submitted'
- Update approval workflow to 4-stage (Requester, Officer, Finance, ED)

## Phase 2: Requester/Officer/Finance/ED Approval (Recommended Next)
**Duration: 2-3 hours**

- Build new approval routes for all 4 levels
- Update templates for each approval stage
- Create role-based dashboard views

## Phase 3: RFQ Distribution (Post-ED)
**Duration: 1-2 hours**

- Create dedicated page for Procurement Officer to send RFQ to vendors
- Auto-transition to `RFQ Sent` status
- Build vendor RFQ response tracking

## Phase 4: Bid Analysis & Authorization
**Duration: 2-3 hours**

- Create bid review page
- Create bid analysis page  
- Build 3-level authorization (Head of Program, Logistics, Finance)

## Phase 5: Contract & PO
**Duration: 2-3 hours**

- Contract generation options
- PO page with ED signature area
- Auto-print and auto-navigation

## Phase 6: Document Upload & Certificates
**Duration: 2-3 hours**

- Document upload page
- Certificate generation (CoA, GRN, Service Completion)
- Print functionality

## Phase 7: Payment Schedule & Finance Integration  
**Duration: 2-3 hours**

- Payment schedule page
- Transaction posting to main ledger
- PV with breakdown view

---

## Recommendation
**This is a 14-20 hour project.** Would you like me to:
1. Start with Phase 1 (Foundation) - most impactful, enables all others
2. Focus on specific phases first
3. Create a simplified version of key workflows

## Next Step
I can start with Phase 1 (Status enums + new tables) right now - should take ~1 hour and will set up everything else. Should I proceed?
