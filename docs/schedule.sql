SELECT s.technician_id,t.name AS technician,s.slot,s.visit_id,
       c.name AS customer,v.appliance,v.status,s.reason
FROM schedule s JOIN visits v ON s.visit_id=v.id
JOIN technicians t ON t.id=s.technician_id
JOIN customers c ON c.id=v.customer_id
WHERE s.active AND s.day=(now() AT TIME ZONE 'Asia/Kolkata')::date + 1
ORDER BY s.technician_id,s.slot;
