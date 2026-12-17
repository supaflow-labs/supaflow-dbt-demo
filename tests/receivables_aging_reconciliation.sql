-- Compare at invoice grain so a missing row cannot cancel out a duplicated balance.
with expected as (
    select invoice_id, customer_id, unpaid_amount, due_date
    from {{ ref('stg_netsuite_invoices') }}
    where unpaid_amount > 0
), actual as (
    select * from {{ ref('receivables_aging') }}
)
select coalesce(e.invoice_id, a.invoice_id) as invoice_id
from expected e full outer join actual a on a.invoice_id = e.invoice_id
where e.invoice_id is null or a.invoice_id is null
   or e.customer_id is distinct from a.netsuite_customer_id
   or e.unpaid_amount is distinct from a.outstanding_amount
   or a.overdue_amount is distinct from
      case when e.due_date < date '{{ var("demo_as_of_date") }}' then e.unpaid_amount else 0 end
   or a.aging_bucket is distinct from case
        when e.due_date is null then 'unknown'
        when e.due_date >= date '{{ var("demo_as_of_date") }}' then 'current'
        when e.due_date >= date '{{ var("demo_as_of_date") }}' - 30 then '1-30'
        when e.due_date >= date '{{ var("demo_as_of_date") }}' - 60 then '31-60'
        when e.due_date >= date '{{ var("demo_as_of_date") }}' - 90 then '61-90'
        else '91+' end
