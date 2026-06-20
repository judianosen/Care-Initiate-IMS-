# Procurement Workflow Redesign Plan

## Current State Analysis
- Location: `main.py` - procurement request routes
- Templates: `templates/procurement_*.html`
- Database: PostgreSQL with procurement_requests, procurement_items, quotations, rfqs, purchase_orders tables

## Target Workflow

### Stage 1: Procurement Request Creation & Multi-Level Approval
1. User creates request (status: `Submitted`)
2. Requester approves
3. Procurement Officer approves
4. Finance Manager reviews & approves
5. Executive Director final approval

### Stage 2: RFQ Distribution (Post-ED Approval)
- Procurement Officer gets dedicated page to send RFQs to pre-registered vendors
- Vendors submit bids/quotations

### Stage 3: Bid Review & Authorization
- Staff can "Review Bids" on receiving page
- "Bid Analysis" button leads to analysis page
- Post-analysis, 3 authorization stages:
  - Head of Program approval
  - Logistics Officer approval
  - Finance Manager approval

### Stage 4: Contract & Purchase Order
- After Finance Manager approval in Stage 3, contract generation page
- Options: Print Contract or Services Contract
- Purchase Order button → PO page
- ED signs PO → auto-print → auto-load delivery/completion docs page

### Stage 5: Document Upload & Certificate Generation
- Upload: Delivery Note, Contract Completion Note, Services Completion Note, Invoice
- Generate & Print: Certificate of Acceptance / Service Completion Note / Goods Received Note (with winner name)
- Payment Schedule button

### Stage 6: Payment & Finance Integration
- Payment Schedule page
- Add transaction to main finance ledger
- Transaction list shows only total
- PV details show breakdown

## Implementation Plan

### Phase 1: Database & Schema
- Add workflow_stage column to track current stage
- Create approval_logs table for multi-level approvals
- Update status enum to match new flow

### Phase 2: Procurement Request Approval (Stages 1-2)
- Update create_procurement_request to set status='Submitted'
- Create multi-level approval routes
- Build approval review templates

### Phase 3: RFQ Distribution (Stage 2)
- Create post-ED-approval RFQ sending page
- Update vendor management

### Phase 4: Bid Analysis & Authorization (Stage 3)
- Create bid review page
- Create bid analysis page
- Create 3-stage authorization after analysis

### Phase 5: Contract & PO (Stage 4)
- Contract generation page
- ED signature page
- Auto-print on ED signature

### Phase 6: Document Upload & Certificates (Stage 5)
- Document upload page
- Certificate generation pages
- Goods Received Note generation

### Phase 7: Payment Schedule (Stage 6)
- Payment schedule page
- Transaction posting to finance ledger
- PV with breakdown view

## Key Challenges
- Complex state management across stages
- Multiple approval chains
- Auto-navigation between stages
- Print functionality integration
- Payment posting to finance system integration
