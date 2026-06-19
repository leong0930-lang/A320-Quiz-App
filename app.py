import streamlit as st
import fitz  # PyMuPDF
import re
import json
import os
import random

# --- 頁面設定 (自動適應手機) ---
st.set_page_config(page_title="A320 題庫系統", page_icon="✈️", layout="centered")

# --- 路徑設定 ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_JSON_FILE = os.path.join(BASE_DIR, "raw_questions.json")
BANK_JSON_FILE = os.path.join(BASE_DIR, "bank_questions.json")
QUIZ_STATE_FILE = os.path.join(BASE_DIR, "quiz_state.json")
PDF_FILE = os.path.join(BASE_DIR, "A320 questions BLANK.pdf")

# --- 讀取與儲存資料 ---
def load_all_data():
    bank = []
    raw = []
    if os.path.exists(BANK_JSON_FILE):
        with open(BANK_JSON_FILE, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            if content: bank = json.loads(content)
    if os.path.exists(RAW_JSON_FILE):
        with open(RAW_JSON_FILE, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            if content: raw = json.loads(content)
    return bank, raw

def save_all_data():
    bank = st.session_state.all_questions[:st.session_state.reviewed_count]
    raw = st.session_state.all_questions[st.session_state.reviewed_count:]
    with open(BANK_JSON_FILE, 'w', encoding='utf-8') as f:
        json.dump(bank, f, ensure_ascii=False, indent=4)
    with open(RAW_JSON_FILE, 'w', encoding='utf-8') as f:
        json.dump(raw, f, ensure_ascii=False, indent=4)

def save_quiz_state():
    with open(QUIZ_STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(st.session_state.quiz_state, f, ensure_ascii=False, indent=4)

# --- PDF 擷取邏輯 ---
def extract_from_pdf():
    if not os.path.exists(PDF_FILE):
        st.error(f"找不到 PDF 檔案！請確保 {PDF_FILE} 存在。")
        return False
        
    doc = fitz.open(PDF_FILE)
    current_q = None
    current_opt = None
    current_category = "綜合題型 (未自動分類)"
    skip_keywords = ["A319/320/321 AIRCRAFT SYSTEMS", "LIMITATIONS & OPERATIONAL PROCEDURES REVIEWER", "A319/320/321 RECURRENT TRAINING", "AIR MACAU", "澳門航空", "FLIGHT TRAINING DIVISION", "YEAR 2010"]
    
    questions = []
    for page in doc:
        blocks = page.get_text("dict").get("blocks", [])
        for block in blocks:
            if "lines" not in block: continue
            for line in block["lines"]:
                line_text = ""
                is_bold = False
                if line["spans"]:
                    first_span = line["spans"][0]
                    font_name = first_span.get("font", "").lower()
                    flags = first_span.get("flags", 0)
                    if "bold" in font_name or (flags & 16): is_bold = True
                    for span in line["spans"]: line_text += span["text"]
                
                line_text = line_text.strip()
                if not line_text: continue
                    
                upper_text = line_text.upper()
                if any(kw in upper_text for kw in skip_keywords) or re.search(r'PAGE\s*\d+', upper_text): continue
                
                if is_bold and line_text.isupper() and len(line_text) < 50 and not re.match(r'^\d+\.', line_text) and not line_text.endswith(('.', ':', '?')):
                    current_category = line_text
                    continue

                if is_bold and re.match(r'^\d+\.', line_text):
                    if current_q: questions.append(current_q)
                    current_q = {"category": current_category, "question": line_text, "options": {"A": "", "B": "", "C": "", "D": "", "E": ""}, "answer": ""}
                    current_opt = None
                elif is_bold and current_q:
                    current_q["question"] += "\n" + line_text
                elif not is_bold and current_q:
                    opt_match = re.match(r'^([A-Z])\.', line_text)
                    if opt_match:
                        current_opt = opt_match.group(1)
                        if current_opt not in current_q["options"]: current_q["options"][current_opt] = ""
                        current_q["options"][current_opt] = line_text[len(current_opt)+1:].strip()
                    elif current_opt:
                        current_q["options"][current_opt] += " " + line_text

    if current_q: questions.append(current_q)
    return questions

# --- 初始化 Session State (記憶體) ---
if 'initialized' not in st.session_state:
    bank, raw = load_all_data()
    st.session_state.all_questions = bank + raw
    
    if not st.session_state.all_questions:
        with st.spinner("首次啟動，正在從 PDF 提取題目..."):
            extracted = extract_from_pdf()
            if extracted:
                st.session_state.all_questions = extracted
                
    # 計算進度
    count = 0
    for q in st.session_state.all_questions:
        if q.get("answer"): count += 1
        else: break
    st.session_state.reviewed_count = count
    
    # 載入測驗進度
    st.session_state.quiz_state = {
        "remaining": [], "wrong": [], "total_initial": 0,
        "correct_first_try": 0, "is_retry": False, "history": []
    }
    if os.path.exists(QUIZ_STATE_FILE):
        with open(QUIZ_STATE_FILE, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            if content: st.session_state.quiz_state = json.loads(content)
            
    # 控制畫面流轉的變數
    st.session_state.answered = False
    st.session_state.user_choice = None
    st.session_state.initialized = True

# --- 側邊欄選單 ---
with st.sidebar:
    st.title("✈️ A320 題庫系統")
    menu = st.radio("功能選單", ["▶️ 測驗模式", "📝 修改題庫", "📊 歷史紀錄"])
    
    st.divider()
    valid_q = [q for q in st.session_state.all_questions if q.get("answer")]
    st.write(f"已收錄題數: {len(valid_q)} 題")

# ==========================================
# 畫面 1：測驗模式
# ==========================================
if menu == "▶️ 測驗模式":
    st.header("複習測驗")
    
    q_state = st.session_state.quiz_state
    
    # 放棄並重新開始按鈕
    if q_state["remaining"] or q_state["wrong"]:
        if st.button("🔄 放棄當前進度並重新開始", type="secondary"):
            hist = q_state.get("history", [])
            st.session_state.quiz_state = {"remaining": [], "wrong": [], "total_initial": 0, "correct_first_try": 0, "is_retry": False, "history": hist}
            save_quiz_state()
            st.rerun()

    # 判斷是否需要開啟新局
    if not q_state["remaining"]:
        if q_state["wrong"]:
            st.warning("💪 本輪所有題目已作答完畢！接下來進入【錯題特訓階段】，直到全數答對！")
            if st.button("開始特訓 🚀"):
                q_state["remaining"] = q_state["wrong"].copy()
                q_state["wrong"] = []
                q_state["is_retry"] = True
                random.shuffle(q_state["remaining"])
                save_quiz_state()
                st.rerun()
        else:
            # 結算畫面
            if q_state["total_initial"] > 0:
                acc = (q_state["correct_first_try"] / q_state["total_initial"]) * 100
                st.success(f"🎉 恭喜完成一次大循環！本輪首次答對率：{acc:.1f}%")
                q_state["history"].append(round(acc, 2))
                
                # 重置
                hist = q_state["history"]
                st.session_state.quiz_state = {"remaining": [], "wrong": [], "total_initial": 0, "correct_first_try": 0, "is_retry": False, "history": hist}
                save_quiz_state()
                
            valid_indices = [i for i, q in enumerate(st.session_state.all_questions) if q.get("answer")]
            if valid_indices:
                st.info("準備好隨時開啟新的測驗。")
                if st.button("▶️ 開始新循環測驗", type="primary", use_container_width=True):
                    random.shuffle(valid_indices)
                    st.session_state.quiz_state["remaining"] = valid_indices
                    st.session_state.quiz_state["total_initial"] = len(valid_indices)
                    save_quiz_state()
                    st.rerun()
            else:
                st.warning("目前題庫沒有答案，請先至「修改題庫」收錄題目。")

    # 測驗進行中畫面
    if q_state["remaining"]:
        q_idx = q_state["remaining"][0]
        q = st.session_state.all_questions[q_idx]
        
        # 進度條與狀態
        mode_text = "🔴 錯題特訓" if q_state["is_retry"] else "🔵 首次測驗"
        current_num = q_state['total_initial'] - len(q_state['remaining']) + 1
        st.caption(f"{mode_text} | 進度: {current_num} / {q_state['total_initial']} | 📌 章節: {q.get('category', '')}")
        
        # 顯示題目
        st.markdown(f"### {q['question']}")
        
        valid_opts = {k: v for k, v in q.get("options", {}).items() if v}
        
        # 作答邏輯
        if not st.session_state.answered:
            st.write("請選擇正確答案：")
            # 在網頁上產生並排的大按鈕
            cols = st.columns(len(valid_opts))
            for i, (k, v) in enumerate(valid_opts.items()):
                with cols[i]:
                    if st.button(k, use_container_width=True):
                        st.session_state.answered = True
                        st.session_state.user_choice = k
                        st.rerun()
            
            # 顯示選項內容
            for k, v in valid_opts.items():
                st.write(f"**{k}.** {v}")
                
        else:
            # 顯示作答結果
            user_ans = st.session_state.user_choice
            is_correct = (user_ans == q["answer"])
            
            if is_correct:
                st.success(f"✅ 答對了！您選擇了 {user_ans}")
                if not q_state["is_retry"] and q_idx not in q_state["wrong"]: # 避免重複加分
                    if "just_scored" not in st.session_state:
                        q_state["correct_first_try"] += 1
                        st.session_state.just_scored = True
            else:
                st.error(f"❌ 答錯了！您選擇了 {user_ans}。\n\n**正確答案是：{q['answer']}**\n\n📖 建議查閱章節：{q.get('category')}")
                if q_idx not in q_state["wrong"]:
                    q_state["wrong"].append(q_idx)
            
            # 顯示完整的題目與選項供複習
            for k, v in valid_opts.items():
                if k == q["answer"]: st.markdown(f"🟩 **{k}. {v}** (正確答案)")
                elif k == user_ans: st.markdown(f"🟥 **{k}. {v}** (您的選擇)")
                else: st.write(f"**{k}.** {v}")
            
            st.divider()
            if st.button("下一題 ➡️", type="primary", use_container_width=True):
                st.session_state.answered = False
                st.session_state.user_choice = None
                if "just_scored" in st.session_state: del st.session_state.just_scored
                q_state["remaining"].pop(0)
                save_quiz_state()
                st.rerun()

# ==========================================
# 畫面 2：修改題庫
# ==========================================
elif menu == "📝 修改題庫":
    st.header("題庫校閱與修改")
    
    total = len(st.session_state.all_questions)
    if total == 0:
        st.warning("題庫空空如也，請確認 PDF 檔案。")
    else:
        # 進度選擇器
        idx = st.number_input("跳轉至題號 (1 - {})".format(total), min_value=1, max_value=total, value=1) - 1
        q = st.session_state.all_questions[idx]
        
        status = "✅ 已收錄" if q.get("answer") else "📝 待收錄"
        st.caption(f"第 {idx+1} 題 / 共 {total} 題 | 狀態: {status} | 章節: {q.get('category')}")
        
        # 編輯區
        new_q_text = st.text_area("題目內容", q["question"], height=150)
        
        st.write("選項：")
        new_opts = {}
        for opt in ["A", "B", "C", "D", "E"]:
            new_opts[opt] = st.text_input(f"選項 {opt}", q.get("options", {}).get(opt, ""))
            
        current_ans = q.get("answer", "")
        st.write(f"目前設定的答案： **{current_ans if current_ans else '無'}**")
        
        cols = st.columns(5)
        for i, opt in enumerate(["A", "B", "C", "D", "E"]):
            with cols[i]:
                if st.button(f"設為 {opt} 並存檔", key=f"save_{opt}"):
                    # 更新資料
                    st.session_state.all_questions[idx]["question"] = new_q_text
                    st.session_state.all_questions[idx]["options"] = new_opts
                    st.session_state.all_questions[idx]["answer"] = opt
                    
                    # 重新計算連續完成度並存檔
                    count = 0
                    for q_check in st.session_state.all_questions:
                        if q_check.get("answer"): count += 1
                        else: break
                    st.session_state.reviewed_count = count
                    save_all_data()
                    
                    st.success(f"已儲存第 {idx+1} 題，答案為 {opt}！")

# ==========================================
# 畫面 3：歷史紀錄
# ==========================================
elif menu == "📊 歷史紀錄":
    st.header("歷次大循環測驗紀錄")
    
    history = st.session_state.quiz_state.get("history", [])
    if not history:
        st.info("目前還沒有紀錄，趕快完成一次大循環吧！")
    else:
        for i, score in enumerate(history):
            st.metric(label=f"第 {i+1} 次大循環 首次正確率", value=f"{score:.1f}%")
            
        st.divider()
        st.write("💡 提示：越多次的循環，正確率應該會越來越高喔！")
