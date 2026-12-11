"""Gate 4: exercise the actual Streamlit app and live Modal client."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path('local_app').resolve()))
from streamlit.testing.v1 import AppTest
from client import ModalLLMClient

results = {"turns": []}
app = AppTest.from_file('local_app/app.py', default_timeout=210).run()
assert not app.exception, [x.message for x in app.exception]
assert len(app.slider) == 4
assert app.slider[0].value == 0.7 and app.slider[1].value == 0.95
assert app.slider[2].value == 1.2 and app.slider[3].value == 2048
results['ui_initial'] = 'PASS: sidebar, sliders, chat input; empty history'
app.slider[3].set_value(256).run()
prompts = [
    'Hãy nhớ mã thử nghiệm là HOA-SEN-42. Trả lời ngắn bằng tiếng Việt rằng bạn đã nhớ.',
    'Mã thử nghiệm tôi vừa gửi là gì? Chỉ trả lời mã.',
    'What is 17 plus 25? Answer in one short sentence.',
    'Một hộp có 3 viên bi đỏ và 2 viên bi xanh. Thêm 4 viên đỏ thì có tổng bao nhiêu viên bi? Trả lời ngắn.',
    'Summarize our conversation in one brief sentence.',
]
for index, prompt in enumerate(prompts):
    started = time.monotonic()
    app.chat_input[0].set_value(prompt).run(timeout=210)
    assert not app.exception, [x.message for x in app.exception]
    assert not app.error, [x.value for x in app.error]
    messages = app.session_state['messages']
    assert len(messages) == 2*(index+1)
    answer = messages[-1]['content']
    assert answer and len(answer) < 8000
    if index == 1:
        assert 'HOA-SEN-42' in answer
    if index == 2:
        assert '42' in answer
    if index == 3:
        assert '9' in answer or 'chín' in answer.lower()
    record = {'turn': index+1, 'prompt': prompt, 'answer': answer, 'seconds': round(time.monotonic()-started,2)}
    results['turns'].append(record)
    print(json.dumps(record,ensure_ascii=False),flush=True)
app.button(key='clear_history').click().run()
assert not app.session_state['messages'] and len(app.chat_message) == 0
results['reset'] = 'PASS: empty session history and no rendered chat messages'
# A fresh request after reset must not contain the old conversation.
app.chat_input[0].set_value('Mã thử nghiệm tôi đã gửi là gì? Nếu không biết, nói không biết, đừng đoán.').run(timeout=210)
assert not app.exception and not app.error
assert len(app.session_state['messages']) == 2
reset_answer = app.session_state['messages'][-1]['content']
assert 'HOA-SEN-42' not in reset_answer
results['reset_new_conversation'] = reset_answer
app.button(key='clear_history').click().run()
results['last_inference_unix'] = time.time()
Path("artifacts/checks").mkdir(parents=True, exist_ok=True)
Path('artifacts/checks/PHASE_4_CHECKS.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
print('GATE_4_CHAT_AND_RESET_OK',flush=True)
