{{ config(materialized='table') }}

-- Keep unmapped finance accounts and never join invoice lines to invoice balances.
with open_invoices as (
    select
        invoice_id,
        customer_id,
        invoice_date,
        due_date,
        unpaid_amount as outstanding_amount,
        date '{{ var("demo_as_of_date") }}' as as_of_date
    from {{ ref('stg_netsuite_invoices') }}
    where unpaid_amount > 0
), aged as (
    select *,
        case when due_date is null then null
             when due_date >= as_of_date then 0
             else {{ dbt.datediff('due_date', 'as_of_date', 'day') }}
        end as days_past_due
    from open_invoices
)
select
    i.invoice_id,
    i.customer_id as netsuite_customer_id,
    c.customer_key,
    c.customer_name,
    i.invoice_date,
    i.due_date,
    i.as_of_date,
    i.days_past_due,
    case
        when i.days_past_due is null then 'unknown'
        when i.days_past_due = 0 then 'current'
        when i.days_past_due <= 30 then '1-30'
        when i.days_past_due <= 60 then '31-60'
        when i.days_past_due <= 90 then '61-90'
        else '91+'
    end as aging_bucket,
    i.outstanding_amount,
    case when i.days_past_due > 0 then i.outstanding_amount else 0 end as overdue_amount
from aged i
left join {{ ref('customer_360') }} c on c.netsuite_customer_id = i.customer_id
