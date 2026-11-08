{#-
  The comment dbt writes at the top of every query, and, with job-label: true
  in dbt_project.yml, the labels BigQuery puts on every job (lesson 9).

  Until lesson 9 no job of ours carried a label: 2,021 jobs and 20.2 GiB
  processed in October-November could only be attributed by the person who ran
  them (docs/costs.md). Datasets and tables can carry labels, but the analysis
  bill is per job: only a job label reaches the query lines of the bill.

  The keys follow the convention of docs/costs.md (team, environment, pipeline,
  layer), plus invocation_id, so that one `dbt build` is one group of jobs, and
  node_id, so that a byte traces back to a model or a test. dbt lower-cases
  label values and turns any other character into "_", up to 63 characters.
  The first three keys are dbt's own and stay first: finops/dbt_runs.py reads
  them.
-#}
{% macro ytno_query_comment(node) -%}
  {%- set layers = {'staging': 'silver', 'intermediate': 'silver', 'marts': 'gold'} -%}
  {%- set c = {
      'app': 'dbt',
      'dbt_version': dbt_version,
      'profile_name': target.profile_name,
      'target_name': target.name,
      'team': 'ytno',
      'environment': 'lab',
      'pipeline': 'ytno-daily',
      'invocation_id': invocation_id,
  } -%}
  {%- if node is not none -%}
    {%- set folder = node.fqn[1] if node.fqn | length > 2 else '' -%}
    {%- do c.update({
        'layer': layers.get(folder, node.resource_type),
        'node_id': node.unique_id,
    }) -%}
  {%- else -%}
    {%- do c.update({'layer': 'ops'}) -%}
  {%- endif -%}
  {{- return(tojson(c)) -}}
{%- endmacro %}
