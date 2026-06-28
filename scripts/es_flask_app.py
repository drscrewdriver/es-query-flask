from flask import Flask, request, jsonify
from integrated_query_processor import IntegratedQueryProcessor

app = Flask(__name__)
processor = IntegratedQueryProcessor()

@app.route("/")
def index():
    return """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<title>ES 查询界面</title>
<style>
body{font-family:system-ui,Arial,sans-serif;margin:0}
.container{max-width:1280px;margin:0 auto;padding:20px}
input,select{padding:8px;margin:6px 0;width:100%}
button{padding:10px 16px;margin-top:12px}
table{border-collapse:collapse;width:100%;margin-top:12px}
th,td{border:1px solid #ddd;padding:10px;text-align:left;font-size:13px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.full{grid-column:1/-1}
.group{display:grid;grid-template-columns:220px 1fr;gap:12px;align-items:center}
.label{font-weight:600}
.control{}
.inline-2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
#status{margin-top:12px;color:#666}
.hidden{display:none}
</style>
</head>
<body>
<div class="container">
<h2>Elasticsearch 查询</h2>
<div class="row">
  <div class="full">
    <label>查询字符串</label>
    <input id="query" placeholder='level:ERROR AND appName:"core-service"' />
  </div>
  <div>
    <label>环境</label>
    <select id="env">
      <option value="dev">dev</option>
      <option value="test">test</option>
      <option value="prod">prod</option>
    </select>
  </div>
  <!-- 查询类型隐藏，后端固定为 system_exception -->
  <div class="group">
    <div class="label"><input type="checkbox" id="use_indices" /> 启用索引覆盖</div>
    <div class="control"><input id="indices" class="hidden" placeholder="app-log-*,sys-log-*" /></div>
  </div>
  <div>
    <div class="group full">
      <div class="label"><input type="checkbox" id="use_start_end" /> 启用开始/结束时间</div>
      <div class="control">
        <div id="start_end_wrap" class="inline-2 hidden">
          <input id="start" placeholder="now-1h 或 2025-12-11T00:00:00Z" />
          <input id="end" placeholder="now 或 2025-12-11T23:59:59Z" />
        </div>
      </div>
    </div>
  </div>
  <div class="group full">
    <div class="label"><input type="checkbox" id="use_timerange" /> 启用预设时间范围</div>
    <div class="control"><select id="timerange_select" class="hidden"><option value="">(空)</option></select></div>
  </div>
  
</div>
<button id="run">执行</button>
<div class="full">
  <label>SQL 查询（留空则直接返回JSON）</label>
  <textarea id="sql" rows="4" style="width:100%" placeholder="SELECT * FROM query_results LIMIT 10"></textarea>
</div>
<div id="status"></div>
<div id="result"></div>
</div>
<script>
function renderTable(rows){
  if(!rows || !rows.length){
    return '<div>无数据</div>';
  }
  const cols = Array.from(rows.reduce((set,row)=>{
    Object.keys(row||{}).forEach(k=>set.add(k));
    return set;
  }, new Set()));
  let html = '<table><thead><tr>' + cols.map(c=>`<th>${c}</th>`).join('') + '</tr></thead><tbody>';
  for(const r of rows){
    html += '<tr>' + cols.map(c=>`<td>${(r[c]!==undefined && r[c]!==null)? String(r[c]).slice(0,500) : ''}</td>`).join('') + '</tr>';
  }
  html += '</tbody></table>';
  return html;
}

async function run(){
  const payload = {
    query: document.getElementById('query').value,
    env: document.getElementById('env').value,
    type: 'system_exception',
    indices: (document.getElementById('use_indices').checked ? (document.getElementById('indices').value || null) : null),
    start: (document.getElementById('use_start_end').checked ? (document.getElementById('start').value || null) : null),
    end: (document.getElementById('use_start_end').checked ? (document.getElementById('end').value || null) : null),
    timerange: (document.getElementById('use_timerange').checked ? (document.getElementById('timerange_select').value || null) : null),
    sql: document.getElementById('sql').value || null
  };
  document.getElementById('status').textContent = '执行中...';
  document.getElementById('result').textContent = '';
  try{
    const res = await fetch('/api/run', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
    const data = await res.json();
    document.getElementById('status').textContent = data.status || '完成';
    if(data.error){
      document.getElementById('result').textContent = data.error;
      return;
    }
    if(data.mode === 'sql'){
      const r = data.sql_result || {};
      const rows = r.results || [];
      document.getElementById('result').innerHTML = renderTable(rows);
    } else {
      const resJson = data.result || {};
      const hits = (resJson.hits && resJson.hits.hits) ? resJson.hits.hits : [];
      const rows = hits.map(h=>h._source||{});
      let html = renderTable(rows);
      const buckets = (((resJson.aggregations||{}).aggs_by_app)||{}).buckets || [];
      if(buckets.length){
        const aggRows = buckets.map(b=>({appName:b.key, count:b.doc_count}));
        html += '<h3>应用统计</h3>' + renderTable(aggRows);
      }
      document.getElementById('result').innerHTML = html;
    }
  }catch(e){
    document.getElementById('status').textContent = '错误';
    document.getElementById('result').textContent = String(e);
  }
}
document.getElementById('run').addEventListener('click', run);
// 加载预设时间范围选项
fetch('/api/time_ranges').then(r=>r.json()).then(d=>{
  const sel = document.getElementById('timerange_select');
  if(Array.isArray(d.options)){
    for(const k of d.options){
      const opt = document.createElement('option');
      opt.value = k; opt.textContent = k; sel.appendChild(opt);
    }
  }
}).catch(()=>{});
// 开关显示逻辑
function bindToggle(cbId, targetIds){
  const cb = document.getElementById(cbId);
  const targets = targetIds.map(id=>document.getElementById(id));
  function apply(){
    const show = cb.checked;
    for(const t of targets){ t.classList.toggle('hidden', !show); }
  }
  cb.addEventListener('change', apply);
  apply();
}
bindToggle('use_indices', ['indices']);
bindToggle('use_start_end', ['start_end_wrap']);
bindToggle('use_timerange', ['timerange_select']);
</script>
</body>
</html>
"""

@app.route("/api/run", methods=["POST"])
def api_run():
    data = request.get_json(force=True)
    q = data.get("query", "")
    env = data.get("env", "dev")
    qt = data.get("type", "system_exception")
    indices = data.get("indices")
    start = data.get("start")
    end = data.get("end")
    tr = data.get("timerange")
    sql = data.get("sql")
    try:
        if sql:
            wf = processor.process_complete_workflow(
                q,
                env,
                qt,
                True,
                True,
                True,
                indices_override=indices,
                start_time=start,
                end_time=end,
                time_range=tr
            )
            # 检测表是否存在
            import sqlite3
            try:
                conn = sqlite3.connect(processor.current_db_path)
                cur = conn.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='query_results'")
                row = cur.fetchone()
                conn.close()
                if not row:
                    return jsonify({"status":"error","error":"no such table: query_results (可能无命中，未创建数据表)"}), 400
            except Exception as e:
                return jsonify({"status":"error","error":str(e)}), 500
            r = processor.execute_sql_query(sql, "json")
            if r.get("status") == "error":
                return jsonify({"status":"error","error": r.get("message")}), 400
            return jsonify({"status":"success","mode":"sql","sql_result": r, "db_path": wf.get("final_db_path")})
        else:
            result = processor.process_direct_output(
                q,
                env,
                qt,
                "json",
                True,
                indices_override=indices,
                start_time=start,
                end_time=end,
                time_range=tr
            )
            return jsonify({"status":"success","mode":"json","result": (result.get("execution", {}) or {}).get("result", {})})
    except Exception as e:
        return jsonify({"status":"error","error":str(e)}), 500

@app.route("/api/time_ranges", methods=["GET"])
def api_time_ranges():
    try:
        cfg = processor.query_processor.config
        opts = list((cfg.get("time_ranges") or {}).keys())
        return jsonify({"status":"success","options": opts})
    except Exception as e:
        return jsonify({"status":"error","error":str(e), "options": []}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
