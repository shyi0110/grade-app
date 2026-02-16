import streamlit as st
import pandas as pd
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import altair as alt

# -------------------------------------------------------------------
# 1. 데이터 불러오기 (하이브리드 버전: 로컬/클라우드 자동 감지)
# -------------------------------------------------------------------
def load_data(user_name, user_pw):
    scope = ['https://spreadsheets.google.com/feeds', 'https://www.googleapis.com/auth/drive']
    
    # [중요] 열쇠 찾는 로직 변경
    try:
        # 1순위: 클라우드(Streamlit Secrets)에 저장된 열쇠가 있는지 확인
        if "gcp_service_account" in st.secrets:
            creds_dict = dict(st.secrets["gcp_service_account"])
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
        # 2순위: 내 컴퓨터에 있는 secrets.json 파일 찾기
        else:
            creds = ServiceAccountCredentials.from_json_keyfile_name('secrets.json', scope)
            
        client = gspread.authorize(creds)
        spreadsheet = client.open('grade_system') # 시트 이름 확인!
        
        # (1) 로그인 확인
        try:
            user_sheet = spreadsheet.worksheet('개인정보')
        except:
            return None, False

        user_records = user_sheet.get_all_records()
        user_df = pd.DataFrame(user_records)
        user_df['비밀번호'] = user_df['비밀번호'].astype(str)

        login_check = user_df[(user_df['이름'] == user_name) & (user_df['비밀번호'] == user_pw)]
        
        if login_check.empty:
            return None, False
        
        # (2) 성적 데이터 수집
        all_scores = []
        worksheets = spreadsheet.worksheets()
        
        for sheet in worksheets:
            if sheet.title == '개인정보':
                continue
                
            data = sheet.get_all_records()
            df = pd.DataFrame(data)
            
            if '과목' not in df.columns:
                df['과목'] = '공통'

            my_record = df[df['이름'] == user_name]
            
            if not my_record.empty:
                row = my_record.iloc[0]
                all_scores.append({
                    '시험명': sheet.title,
                    '과목': row['과목'],
                    '내점수': row['내점수'],
                    '반평균': row['반평균'],
                    '상위50_평균': row['상위50_평균']
                })
                
        return pd.DataFrame(all_scores), True

    except Exception as e:
        # 에러 내용을 화면엔 안 보여주고(보안), 로그로만 남김
        print(f"오류 발생: {e}")
        return None, False

# -------------------------------------------------------------------
# 2. 메인 화면 로직
# -------------------------------------------------------------------
st.set_page_config(page_title="성적 확인 시스템", page_icon="📈")

if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False

# 로그인 화면
if not st.session_state['logged_in']:
    st.title("🔒 학부모 성적 확인 로그인")
    with st.form("login_form"):
        input_name = st.text_input("학생 이름")
        input_pw = st.text_input("비밀번호", type="password")
        submit_button = st.form_submit_button("조회하기")

        if submit_button:
            result, is_success = load_data(input_name, input_pw)
            if is_success:
                st.session_state['logged_in'] = True
                st.session_state['user_name'] = input_name
                st.session_state['my_data'] = result
                st.rerun()
            else:
                st.error("정보가 일치하지 않거나 오류가 발생했습니다.")

# 성적 대시보드
else:
    st.title(f"📊 {st.session_state['user_name']} 학생의 성적표")
    
    raw_data = st.session_state['my_data']
    
    if not raw_data.empty:
        subject_list = raw_data['과목'].unique()
        selected_subject = st.selectbox("확인할 과목을 선택하세요 👇", subject_list)
        
        my_data = raw_data[raw_data['과목'] == selected_subject]
        
        st.divider()

        if not my_data.empty:
            last_exam = my_data.iloc[-1]
            st.subheader(f"📌 {last_exam['시험명']} 결과 ({selected_subject})")
            
            col1, col2, col3 = st.columns(3)
            col1.metric("내 점수", f"{last_exam['내점수']}점")
            col2.metric("반 평균", f"{int(last_exam['반평균'])}점")
            col3.metric("상위 50%", f"{int(last_exam['상위50_평균'])}점")
            
            st.subheader(f"📈 {selected_subject} 성적 변화 추이")
            
            chart_data = my_data.melt(id_vars=['시험명'], 
                                    value_vars=['내점수', '반평균', '상위50_평균'], 
                                    var_name='구분', value_name='점수')
            
            c = alt.Chart(chart_data).mark_line(point=True).encode(
                x=alt.X('시험명', axis=alt.Axis(labelAngle=0), sort=None),
                y=alt.Y('점수', scale=alt.Scale(domain=[0, 100])),
                color=alt.Color('구분', legend=alt.Legend(title="구분", orient="top")),
                tooltip=['시험명', '구분', '점수']
            ).properties(height=400).interactive()

            st.altair_chart(c, use_container_width=True)
            
            with st.expander("상세 기록 보기"):
                st.dataframe(my_data)
        else:
            st.info("선택한 과목의 시험 기록이 없습니다.")
    else:
        st.warning("데이터가 없습니다.")

    if st.button("로그아웃"):
        st.session_state['logged_in'] = False
        st.rerun()