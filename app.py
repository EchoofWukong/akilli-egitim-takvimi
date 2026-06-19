import streamlit as st
import pdfplumber
import json
import os
import re
import difflib
import uuid
from datetime import datetime
from collections import defaultdict

DATA_FILE = "akilli_takvim_verileri.json"

# --- YÖNETİCİ (ADMIN) LİSTESİ ---
ADMIN_USERS = ["Öğr. Gör. Halil ARSLAN", "Öğr. Gör. Saliha Gülsen KESKİN"]

# --- TERTEMİZ BAŞLANGIÇ (SIFIR VERİTABANI) ---
DEFAULT_DB = {
    "metadata": {
        "teachers": ["Öğr. Gör. Halil ARSLAN", "Öğr. Gör. Saliha Gülsen KESKİN", "Dr. Öğr. Üyesi Özgür Doğan Gürcü", "Öğr. Gör. Bilal Torkul"],
        "classrooms": ["Klavye Laboratuvarı", "Amfi 1", "KBU Derslik", "Uzaktan Eğitim", "Bilinmiyor"],
        "courses": []
    },
    "schedules": []
}

# --- AKILLI METİN VE TÜRKÇE KARAKTER DÜZELTİCİ ---
def normalize_text(text):
    text = str(text).lower().strip()
    replacements = {'ö': 'o', 'ü': 'u', 'ı': 'i', 'i̇': 'i', 'ş': 's', 'ç': 'c', 'ğ': 'g'}
    for tr_char, eng_char in replacements.items():
        text = text.replace(tr_char, eng_char)
    return text

# --- VERİ YÖNETİMİ ---
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if "metadata" not in data:
                    return DEFAULT_DB.copy()
                return data
        except:
            return DEFAULT_DB.copy()
    return DEFAULT_DB.copy()

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def extract_day_number(date_str):
    match = re.search(r'\d+', date_str)
    return int(match.group()) if match else 0

# --- KART İÇİ DÜZENLEME FORMU ---
def render_edit_form(c, db):
    st.markdown("---")
    st.markdown("#### ⚙️ Dersi Düzenle")
    with st.form(key=f"edit_form_{c['id']}"):
        
        new_sub = st.text_input("Ders/Sınav Adı (Kendiniz Yazın)", value=c.get('subject', ''))
        
        rooms = db["metadata"]["classrooms"].copy()
        if c.get('classroom') not in rooms:
            rooms.append(c.get('classroom', 'Bilinmiyor'))
        room_idx = rooms.index(c['classroom']) if c.get('classroom') in rooms else 0
        new_room = st.selectbox("Sınıf / Derslik Seçin", rooms, index=room_idx)
        
        teachers = db["metadata"]["teachers"].copy()
        if c.get('instructor') not in teachers:
            teachers.append(c.get('instructor', 'Bilinmiyor'))
        teacher_idx = teachers.index(c['instructor']) if c.get('instructor') in teachers else 0
        new_inst = st.selectbox("Öğretmen Seçin", teachers, index=teacher_idx)
        
        hours = [f"{str(h).zfill(2)}:00" for h in range(8, 23)]
        start_idx = hours.index(c['time']) if c.get('time') in hours else 1
        end_idx = hours.index(c['endTime']) if c.get('endTime') in hours else 2
        
        c1, c2 = st.columns(2)
        new_start = c1.selectbox("Başlangıç Saati", hours, index=start_idx)
        new_end = c2.selectbox("Bitiş Saati", hours, index=end_idx)
        
        col_save, col_cancel = st.columns(2)
        if col_save.form_submit_button("💾 Kaydet", type="primary"):
            c['subject'] = new_sub
            c['classroom'] = new_room
            c['instructor'] = new_inst
            c['time'] = new_start
            c['endTime'] = new_end
            save_data(db)
            st.session_state['editing_id'] = None
            st.rerun()
        if col_cancel.form_submit_button("❌ İptal"):
            st.session_state['editing_id'] = None
            st.rerun()

# --- PDF OKUYUCU MOTORU ---
def parse_pdf_for_teacher(pdf_file, teacher_name, is_exam=False, import_all=False):
    extracted_classes = []
    # PAZARTESI/PAZAR ve CUMA/CUMARTESİ EZİLME HATASI DÜZELTİLDİ: Kelime uzunluğuna göre sıralanarak çözüldü
    days_keywords = sorted(['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'], key=len, reverse=True)
    
    ignore_titles = ['öğr.', 'gör.', 'dr.', 'prof.', 'doç.', 'öğr', 'gör', 'üyesi']
    teacher_parts = [normalize_text(p) for p in teacher_name.split() if p.lower() not in ignore_titles]
    
    try:
        with pdfplumber.open(pdf_file) as pdf:
            
            if not import_all:
                found_teacher_in_doc = False
                for page in pdf.pages:
                    text = page.extract_text() or ""
                    if all(part in normalize_text(text) for part in teacher_parts):
                        found_teacher_in_doc = True
                        break
                
                if not found_teacher_in_doc:
                    st.error("⚠️ HATA: Yüklediğiniz PDF'te adınız (veya seçilen hoca adı) bulunmuyor. Program hatalı veya eksik olduğundan aktarım durduruldu!")
                    return []

            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    if not table: continue
                    
                    day_columns = {}
                    start_row_idx = 0
                    for row_idx, row in enumerate(table):
                        found_day = False
                        for col_idx, cell_content in enumerate(row):
                            if cell_content:
                                cell_str = str(cell_content).replace('\n', ' ')
                                for day in days_keywords:
                                    if day.lower() in cell_str.lower():
                                        day_columns[col_idx] = {"day": day, "full_header": cell_str.strip()}
                                        found_day = True
                                        break # DİKKAT: Doğru günü bulunca kır! (Pazartesi'yi ezip Pazar yapmaması için)
                        if found_day:
                            start_row_idx = row_idx + 1
                            break
                    
                    if not day_columns: continue
                    
                    for row in table[start_row_idx:]:
                        if not row or not row[0]: continue
                        
                        time_str = str(row[0]).replace('.', ':').strip()
                        times = re.findall(r'\d{2}:\d{2}', time_str)
                        if len(times) < 2: continue
                        
                        start_time = times[0]
                        end_time = times[-1]
                        
                        for col_idx, cell_content in enumerate(row):
                            if col_idx in day_columns and cell_content:
                                clean_cell = normalize_text(str(cell_content).replace('\n', ' '))
                                
                                should_add = False
                                if import_all:
                                    should_add = True
                                elif all(part in clean_cell for part in teacher_parts):
                                    should_add = True
                                        
                                if should_add:
                                    day_info = day_columns[col_idx]
                                    lines = [line.strip() for line in str(cell_content).split('\n') if line.strip()]
                                    if not lines: continue
                                    
                                    subject = lines[0]
                                    classroom = "Bilinmiyor"
                                    instructor = teacher_name if not import_all else "Öğretmen Belirtilmemiş"
                                    
                                    for line in lines[1:]:
                                        l_lower = line.lower()
                                        if any(k in l_lower for k in ["amfi", "lab", "derslik", "salon", "uzaktan"]):
                                            classroom = line
                                        elif any(k in l_lower for k in ["öğr.", "gör.", "dr.", "prof."]):
                                            instructor = line
                                            
                                    # ID HATASI DÜZELTİLDİ: Benzersiz UUID kullanıldı
                                    extracted_classes.append({
                                        "id": f"pdf_{uuid.uuid4().hex[:8]}_{col_idx}_{start_time}",
                                        "type": "exam" if is_exam else "lesson",
                                        "day": day_info['day'],
                                        "date_str": day_info['full_header'],
                                        "time": start_time,
                                        "endTime": end_time,
                                        "subject": subject,
                                        "classroom": classroom,
                                        "instructor": instructor
                                    })
    except Exception as e:
        st.error(f"PDF işlenirken bir hata oluştu: {e}")
        
    return extracted_classes

# --- SAYFA AYARLARI ---
st.set_page_config(page_title="Akıllı Eğitim Takvimi", page_icon="🗓️", layout="wide")

if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False
if 'teacher_name' not in st.session_state:
    st.session_state['teacher_name'] = ""
if 'editing_id' not in st.session_state:
    st.session_state['editing_id'] = None

db = load_data()

# ================== GİRİŞ EKRANI ==================
if not st.session_state['logged_in']:
    col1, col2, col3 = st.columns([1,2,1])
    with col2:
        st.title("🎓 Akıllı Takvim & Asistan")
        st.markdown("Sisteme giriş yaparak yönetim paneline erişin.")
        
        t_name = st.text_input("Adınız Soyadınız (Örn: Halil Arslan)")
        
        if st.button("Sisteme Giriş Yap", use_container_width=True):
            input_name = t_name.strip()
            if input_name:
                norm_input = normalize_text(input_name)
                matched_teacher = None
                
                db_teachers_norm = {normalize_text(t): t for t in db["metadata"]["teachers"]}
                matches = difflib.get_close_matches(norm_input, list(db_teachers_norm.keys()), n=1, cutoff=0.55)
                
                if matches:
                    matched_teacher = db_teachers_norm[matches[0]]
                else:
                    input_parts = norm_input.split()
                    for db_norm, original_t in db_teachers_norm.items():
                        if all(part in db_norm for part in input_parts):
                            matched_teacher = original_t
                            break
                
                if matched_teacher:
                    st.session_state['teacher_name'] = matched_teacher
                else:
                    st.session_state['teacher_name'] = input_name
                    db["metadata"]["teachers"].append(input_name)
                    save_data(db)
                    
                st.session_state['logged_in'] = True
                st.rerun()

# ================== ANA UYGULAMA (DASHBOARD) ==================
else:
    active_teacher = st.session_state['teacher_name']
    is_admin = active_teacher in ADMIN_USERS
    
    teacher_schedule = [s for s in db["schedules"] if active_teacher.lower() in s.get("instructor", "").lower()]
    
    st.sidebar.title(f"👤 {active_teacher}")
    if is_admin:
        st.sidebar.success("👑 Yönetici Yetkisi Aktif")
        
    menu_options = [
        "🏠 Canlı Takvim (Bugün)", 
        "📂 PDF Program Yükle", 
        "📆 Haftalık Ders Programım", 
        "📝 2 Haftalık Sınav Takvimi", 
        "⚙️ Sistem Veri Yönetimi",
        "➕ Program Planla"
    ]
    
    if is_admin:
        menu_options.append("👑 Genel Yönetim (Dashboard)")
        
    menu = st.sidebar.radio("Navigasyon", menu_options)
    
    if st.sidebar.button("🚪 Çıkış Yap"):
        st.session_state['logged_in'] = False
        st.rerun()

    now = datetime.now()
    current_time = now.strftime("%H:%M")
    days_tr = {0: 'Pazartesi', 1: 'Salı', 2: 'Çarşamba', 3: 'Perşembe', 4: 'Cuma', 5: 'Cumartesi', 6: 'Pazar'}
    current_day = days_tr[now.weekday()]

    if menu == "🏠 Canlı Takvim (Bugün)":
        st.header(f"📅 Bugünün Özeti: {current_day}")
        
        today_classes = [c for c in teacher_schedule if c['day'] == current_day]
        today_classes.sort(key=lambda x: x['time'])
        
        lesson_time_counts = defaultdict(int)
        exam_time_counts = defaultdict(int)
        for c in today_classes:
            if c['type'] == 'lesson':
                lesson_time_counts[c['time']] += 1
            else:
                exam_time_counts[c['time']] += 1
            
        if not today_classes:
            st.success("🎉 Bugün sistemde kayıtlı bir dersiniz veya sınavınız bulunmuyor.")
        else:
            for c in today_classes:
                start = c['time']
                end = c['endTime']
                icon = "📝" if c['type'] == 'exam' else "📚"
                is_conflict = (exam_time_counts[start] > 1) if c['type'] == 'exam' else (lesson_time_counts[start] > 1)
                
                if is_conflict:
                    st.error(f"⚠️ ÇAKIŞMA: {start} - {end} | {icon} {c['subject']} | 📍 {c['classroom']} (Aynı saatte başka kaydınız var!)")
                elif current_time > end:
                    st.info(f"✅ **{start} - {end}** | {icon} {c['subject']} | 📍 {c['classroom']} (Tamamlandı)")
                elif start <= current_time <= end:
                    st.success(f"🔥 **{start} - {end}** | {icon} {c['subject']} | 📍 {c['classroom']} (ŞU AN DEVAM EDİYOR)")
                else:
                    st.warning(f"⏳ **{start} - {end}** | {icon} {c['subject']} | 📍 {c['classroom']} (YAKLAŞAN ETKİNLİK)")

    elif menu == "📂 PDF Program Yükle":
        st.header("📄 PDF'ten Otomatik Program Çek")
        if is_admin:
            st.info("💡 Yönetici olarak okuldaki tüm programı veya sadece kendi programınızı çekebilirsiniz.")
        else:
            st.info(f"💡 Sadece **{active_teacher}** adına olan kayıtlar çekilecektir.")
        
        pdf_type = st.radio("Yüklenen Belge Türü Nedir?", ["📚 Dönemlik Ders Programı", "📝 Sınav Programı"])
        is_exam = True if pdf_type == "📝 Sınav Programı" else False
        
        import_all = False
        if is_admin:
            import_all = st.checkbox("👑 YÖNETİCİ: Hepsini Geçir (Hoca ismine bakmaksızın TÜM okulu aktar)", value=False)
            
        uploaded_file = st.file_uploader("PDF Dosyasını Seçin", type="pdf")
        
        if uploaded_file is not None:
            if st.button("PDF'i Analiz Et ve Takvime Ekle", type="primary"):
                with st.spinner("PDF taranıyor ve kayıtlar kontrol ediliyor..."):
                    extracted_data = parse_pdf_for_teacher(uploaded_file, active_teacher, is_exam, import_all)
                    
                    if extracted_data:
                        existing_ids = [item.get('id') for item in db["schedules"]]
                        added_count = 0
                        for new_item in extracted_data:
                            if new_item['id'] not in existing_ids:
                                db["schedules"].append(new_item)
                                added_count += 1
                        save_data(db)
                        st.success(f"✅ Başarılı! Sisteme {added_count} adet yeni kayıt aktarıldı.")

    elif menu == "📆 Haftalık Ders Programım":
        st.header("📆 Haftalık Dönem Dersleri")
        
        lessons = [c for c in teacher_schedule if c.get('type', 'lesson') == 'lesson']
        days = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma']
        cols = st.columns(5)
        
        for idx, day in enumerate(days):
            with cols[idx]:
                st.subheader(day)
                day_classes = [c for c in lessons if c['day'] == day]
                day_classes.sort(key=lambda x: x['time'])
                
                time_counts = defaultdict(int)
                for c in day_classes: time_counts[c['time']] += 1
                
                if not day_classes:
                    st.write("Boş")
                else:
                    for c in day_classes:
                        is_conflict = time_counts[c['time']] > 1
                        with st.container(border=True):
                            if is_conflict:
                                st.error("⚠️ ÇAKIŞMA", icon="🚨")
                            st.markdown(f"**{c['time']} - {c['endTime']}**")
                            st.markdown(f"📚 {c['subject']}")
                            st.caption(f"👤 {c['instructor']} \n\n 📍 {c['classroom']}")
                            
                            btn_c1, btn_c2 = st.columns(2)
                            if btn_c1.button("✏️ Düzenle", key=f"edit_{c['id']}"):
                                st.session_state['editing_id'] = c['id']
                                st.rerun()
                            if btn_c2.button("🗑️ Sil", key=f"del_{c['id']}"):
                                db["schedules"] = [s for s in db["schedules"] if s["id"] != c["id"]]
                                save_data(db)
                                st.rerun()
                            
                            if st.session_state.get('editing_id') == c['id']:
                                render_edit_form(c, db)

    elif menu == "📝 2 Haftalık Sınav Takvimi":
        st.header("📝 Sınav Haftası (Vize / Final)")
        exams = [c for c in teacher_schedule if c.get('type') == 'exam']
        
        if not exams:
            st.info("Size ait bir sınav kaydı bulunamadı.")
        else:
            unique_dates = list(set([c.get('date_str', c['day']) for c in exams]))
            unique_dates.sort(key=extract_day_number)
            
            week1_dates = []
            week2_dates = []
            seen_days = set()
            
            for d_str in unique_dates:
                day_name = next((d for d in ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'] if d.lower() in d_str.lower()), "")
                if day_name in seen_days and day_name != "":
                    week2_dates.append(d_str)
                elif len(week2_dates) > 0:
                    week2_dates.append(d_str)
                else:
                    week1_dates.append(d_str)
                    seen_days.add(day_name)
            
            tab1, tab2 = st.tabs(["📌 1. Hafta Sınavları", "📌 2. Hafta Sınavları"])
            
            for tab, week_dates in zip([tab1, tab2], [week1_dates, week2_dates]):
                with tab:
                    if not week_dates: 
                        st.info("Bu haftaya ait sınav bulunmuyor.")
                    else:
                        w_cols = st.columns(len(week_dates))
                        for idx, d_str in enumerate(week_dates):
                            with w_cols[idx]:
                                clean_header = d_str.replace("(", "").replace(")", "")
                                st.markdown(f"**{clean_header}**")
                                day_exams = [c for c in exams if c.get('date_str', c['day']) == d_str]
                                day_exams.sort(key=lambda x: x['time'])
                                
                                for c in day_exams:
                                    with st.container(border=True):
                                        st.markdown(f"**{c['time']} - {c['endTime']}**")
                                        st.markdown(f"✏️ {c['subject']}")
                                        st.caption(f"👤 {c['instructor']} \n\n 📍 {c['classroom']}")
                                        
                                        b1, b2 = st.columns(2)
                                        if b1.button("✏️ Düzenle", key=f"ex_edit_{c['id']}"):
                                            st.session_state['editing_id'] = c['id']
                                            st.rerun()
                                        if b2.button("🗑️ Sil", key=f"ex_del_{c['id']}"):
                                            db["schedules"] = [s for s in db["schedules"] if s["id"] != c["id"]]
                                            save_data(db)
                                            st.rerun()
                                            
                                        if st.session_state.get('editing_id') == c['id']:
                                            render_edit_form(c, db)

    elif menu == "⚙️ Sistem Veri Yönetimi":
        st.header("⚙️ Sistem Veritabanı Yönetimi")
        tab_t, tab_r, tab_c = st.tabs(["👨‍🏫 Hocalar", "🏫 Sınıflar/Derslikler", "📚 Dersler"])
        
        with tab_t:
            new_t = st.text_input("Yeni Hoca Ekle", key="in_t")
            if st.button("Hoca Ekle"):
                if new_t:
                    db["metadata"]["teachers"].append(new_t)
                    save_data(db)
                    st.rerun()
            st.divider()
            for t in db["metadata"]["teachers"]:
                c1, c2 = st.columns([4, 1])
                c1.write(t)
                if c2.button("Sil", key=f"del_t_{t}"):
                    db["metadata"]["teachers"].remove(t)
                    save_data(db)
                    st.rerun()

        with tab_r:
            new_r = st.text_input("Yeni Sınıf/Derslik Ekle", key="in_r")
            if st.button("Sınıf Ekle"):
                if new_r:
                    db["metadata"]["classrooms"].append(new_r)
                    save_data(db)
                    st.rerun()
            st.divider()
            for r in db["metadata"]["classrooms"]:
                c1, c2 = st.columns([4, 1])
                c1.write(r)
                if c2.button("Sil", key=f"del_r_{r}"):
                    db["metadata"]["classrooms"].remove(r)
                    save_data(db)
                    st.rerun()

        with tab_c:
            new_c = st.text_input("Yeni Ders Ekle", key="in_c")
            if st.button("Ders Ekle"):
                if new_c:
                    db["metadata"]["courses"].append(new_c)
                    save_data(db)
                    st.rerun()
            st.divider()
            for c in db["metadata"]["courses"]:
                c1, c2 = st.columns([4, 1])
                c1.write(c)
                if c2.button("Sil", key=f"del_c_{c}"):
                    db["metadata"]["courses"].remove(c)
                    save_data(db)
                    st.rerun()

    elif menu == "➕ Program Planla":
        st.header("➕ Açılır Menülerle Yeni Kayıt Planla")
        with st.form("manuel_planlama"):
            c_type = st.radio("İşlem Türünü Seçin", ["Ders", "Sınav"], horizontal=True)
            c_course = st.selectbox("Ders Seçiniz (Dönem - Adı)", db["metadata"]["courses"] if db["metadata"]["courses"] else ["Lütfen Önce Ders Ekleyin"])
            c_teacher = st.selectbox("Öğretim Görevlisi Seçiniz", db["metadata"]["teachers"])
            c_room = st.selectbox("Sınıf / Derslik Seçiniz", db["metadata"]["classrooms"] if db["metadata"]["classrooms"] else ["Lütfen Önce Sınıf Ekleyin"])
            
            c_day = st.selectbox("Gün", ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'])
            
            hours = [f"{str(h).zfill(2)}:00" for h in range(8, 23)]
            col_t1, col_t2 = st.columns(2)
            c_start = col_t1.selectbox("Başlangıç Saati", hours, index=1)
            c_end = col_t2.selectbox("Bitiş Saati", hours, index=2)
            
            if st.form_submit_button("Sisteme Kaydet", type="primary"):
                new_entry = {
                    "id": f"manuel_{uuid.uuid4().hex[:8]}",
                    "type": "exam" if c_type == "Sınav" else "lesson",
                    "day": c_day,
                    "date_str": c_day,
                    "time": c_start,
                    "endTime": c_end,
                    "subject": c_course,
                    "classroom": c_room,
                    "instructor": c_teacher
                }
                db["schedules"].append(new_entry)
                save_data(db)
                st.success("Kayıt başarıyla eklendi!")
                st.rerun()

    # --- YÖNETİCİ DASHBOARD PANELİ ---
    elif is_admin and menu == "👑 Genel Yönetim (Dashboard)":
        st.header("👑 Yönetici Dashboard")
        st.markdown("Okuldaki **tüm dersleri, sınavları ve derslik durumlarını** buradan yönetebilirsiniz.")
        
        tab_list, tab_rooms, tab_exams = st.tabs(["🗂️ Tüm Kayıtlar & Yönetim", "🚪 Derslik Durumları", "📝 Genel Sınav Takibi"])
        
        with tab_list:
            st.subheader("Tüm Hocaların Programları")
            all_teachers = list(set([s["instructor"] for s in db["schedules"]]))
            selected_teacher = st.selectbox("Hoca Filtrele", ["Tümü"] + all_teachers)
            
            filtered_schedules = db["schedules"]
            if selected_teacher != "Tümü":
                filtered_schedules = [s for s in db["schedules"] if s["instructor"] == selected_teacher]
            
            if not filtered_schedules:
                st.info("Kayıt bulunamadı. Lütfen önce PDF yükleyin veya manuel planlama yapın.")
            else:
                for c in sorted(filtered_schedules, key=lambda x: (x['day'], x['time'])):
                    with st.container(border=True):
                        col_text, b1, b2 = st.columns([6, 1, 1])
                        icon = "📝" if c.get('type') == 'exam' else "📚"
                        col_text.write(f"**{c['instructor']}** | {c.get('date_str', c['day'])} {c['time']} - {c['subject']} {icon} ({c['classroom']})")
                        
                        if b1.button("✏️", key=f"adm_edit_{c['id']}", help="Düzenle"):
                            st.session_state['editing_id'] = c['id']
                            st.rerun()
                        if b2.button("🗑️", key=f"adm_del_{c['id']}", help="Sil"):
                            db["schedules"] = [s for s in db["schedules"] if s["id"] != c["id"]]
                            save_data(db)
                            st.rerun()
                            
                        if st.session_state.get('editing_id') == c['id']:
                            render_edit_form(c, db)

        with tab_rooms:
            st.subheader("Derslik Doluluk Analizi")
            c1, c2 = st.columns(2)
            check_day = c1.selectbox("Gün Seçin", ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'], key="room_day")
            
            fixed_hours = [f"{str(h).zfill(2)}:00" for h in range(8, 23)]
            check_time_str = c2.selectbox("Saat Seçin", fixed_hours, key="room_time")
            
            occupied_rooms = []
            for s in db["schedules"]:
                if s["day"] == check_day and s["time"] <= check_time_str < s["endTime"]:
                    occupied_rooms.append((s["classroom"], s["instructor"], s["subject"]))
                    
            st.markdown(f"**{check_day} {check_time_str}** İtibarıyla Derslik Durumu:")
            
            all_classrooms = db["metadata"]["classrooms"]
            occupied_names = [r[0] for r in occupied_rooms]
            empty_rooms = [r for r in all_classrooms if r not in occupied_names]
            
            c3, c4 = st.columns(2)
            with c3:
                st.success("🟢 BOŞ DERSLİKLER")
                for er in empty_rooms:
                    st.write(f"- {er}")
            with c4:
                st.error("🔴 DOLU DERSLİKLER")
                for ro in occupied_rooms:
                    st.write(f"- **{ro[0]}** ({ro[1]} - {ro[2]})")

        with tab_exams:
            st.subheader("Tüm Okulun Sınavları")
            all_exams = [c for c in db["schedules"] if c.get('type') == 'exam']
            
            if not all_exams:
                st.info("Sisteme kayıtlı sınav bulunmuyor.")
            else:
                all_exams.sort(key=lambda x: (extract_day_number(x.get('date_str', x['day'])), x['time']))
                for c in all_exams:
                    with st.container(border=True):
                        st.markdown(f"**{c.get('date_str', c['day'])} | {c['time']} - {c['endTime']}**")
                        st.markdown(f"✏️ {c['subject']}")
                        st.caption(f"👤 Gözetmen: {c['instructor']} | 📍 {c['classroom']}")