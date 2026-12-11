import json,time,sys
from pathlib import Path
import modal
sys.path.insert(0,str(Path('local_app').resolve()))
from streamlit.testing.v1 import AppTest
p=Path('artifacts/checks/PHASE_4_CHECKS.json')
results=json.loads(p.read_text(encoding='utf-8'))
fn=modal.Function.from_name('gemma4-crack-chatbot','serve')
for index in range(10):
    elapsed=time.time()-results['last_inference_unix']
    stats=fn.get_current_stats()
    print(f'IDLE {elapsed:.1f}s; {stats}',flush=True)
    if elapsed>=180 and stats.num_total_runners==0:
        results['scale_to_zero']={'idle_seconds':round(elapsed,1),'num_total_runners':0,'num_running_inputs':stats.num_running_inputs}
        break
    if index==9:
        raise RuntimeError('Container not zero within observation window; do not claim scale-to-zero pass')
    time.sleep(30)
p.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
app=AppTest.from_file('local_app/app.py',default_timeout=210).run()
assert not app.exception
app.slider[3].set_value(256).run()
started=time.monotonic()
app.chat_input[0].set_value('Trả lời ngắn bằng tiếng Việt: 2 cộng 3 bằng mấy?').run(timeout=210)
assert not app.exception, [x.message for x in app.exception]
assert not app.error, [x.value for x in app.error]
answer=app.session_state['messages'][-1]['content']
assert '5' in answer or 'năm' in answer.lower()
results['cold_start_after_zero']={'seconds':round(time.monotonic()-started,2),'answer':answer,'ui_exception_count':len(app.exception)}
results['last_inference_unix']=time.time()
p.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
print('COLD_START_UI_OK',results['cold_start_after_zero'],flush=True)
