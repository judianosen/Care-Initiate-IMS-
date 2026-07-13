-- Fix enforce_payroll_status_transition():
-- 1. 'draft' is not a valid payroll_status enum value and caused cast errors on any UPDATE.
-- 2. Status transition rules should only run when status actually changes.

CREATE OR REPLACE FUNCTION public.enforce_payroll_status_transition()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    -- No changes after paid
    IF OLD.status = 'paid' THEN
        RAISE EXCEPTION 'Payroll already paid cannot be modified';
    END IF;

    -- Only enforce transition rules when status changes
    IF OLD.status IS DISTINCT FROM NEW.status THEN
        -- Approved payroll cannot move backward to pending/processed
        IF OLD.status = 'approved' AND NEW.status IN ('pending', 'processed') THEN
            RAISE EXCEPTION 'Invalid backward transition from approved';
        END IF;

        IF NOT validate_payroll_status_transition(OLD.status, NEW.status) THEN
            RAISE EXCEPTION 'Invalid payroll status transition: % -> %', OLD.status, NEW.status;
        END IF;

        -- Lock after approval
        IF NEW.status = 'approved' THEN
            NEW.locked := TRUE;
        END IF;
    END IF;

    RETURN NEW;
END;
$function$;
