-- Query 1: Top 10 elements by Importance for the first SOC found
WITH picked AS (
  SELECT soc_code FROM dim_occupation
  WHERE soc_code IS NOT NULL
  LIMIT 1
)
SELECT e.element_name,
       ROUND(AVG(f.data_value), 2) AS avg_importance
FROM fact_occupation_element f
JOIN dim_element     e USING (element_id)
JOIN dim_occupation  o USING (occupation_id)
JOIN dim_scale       s USING (scale_id)
CROSS JOIN picked    p
WHERE s.scale_name = 'Importance'
  AND o.soc_code = p.soc_code
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10;

-- Query 2: Compare the first two SOC codes on shared elements
WITH picked AS (
  SELECT soc_code
  FROM dim_occupation
  WHERE soc_code IS NOT NULL
  LIMIT 2
),
pairs AS (
  SELECT MIN(soc_code) AS soc_a, MAX(soc_code) AS soc_b FROM picked
)
SELECT e.element_name,
       ROUND(AVG(CASE WHEN o.soc_code = pr.soc_a THEN f.data_value END), 2) AS occ_a_importance,
       ROUND(AVG(CASE WHEN o.soc_code = pr.soc_b THEN f.data_value END), 2) AS occ_b_importance
FROM fact_occupation_element f
JOIN dim_element     e USING (element_id)
JOIN dim_occupation  o USING (occupation_id)
JOIN dim_scale       s USING (scale_id)
CROSS JOIN pairs     pr
WHERE s.scale_name = 'Importance'
  AND o.soc_code IN (pr.soc_a, pr.soc_b)
GROUP BY 1
HAVING COUNT(DISTINCT o.soc_code) = 2
ORDER BY 1;

-- Query 3: Heatmap base — average Importance by major group × element type
SELECT o.major_group,
       e.element_type,
       ROUND(AVG(f.data_value), 2) AS avg_importance
FROM fact_occupation_element f
JOIN dim_element     e USING (element_id)
JOIN dim_occupation  o USING (occupation_id)
JOIN dim_scale       s USING (scale_id)
WHERE s.scale_name = 'Importance'
GROUP BY 1, 2
ORDER BY 1, 2;
