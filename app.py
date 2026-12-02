import streamlit as st
import requests
from PIL import Image, ImageEnhance, ImageDraw
import io
import base64
import numpy as np
import cv2
from streamlit_cropper import st_cropper
# --- 0. 系統安全鎖 (防路人攻擊) ---
st.set_page_config(page_title="居留證大頭照與列印排版系統", layout="centered")
if 'processed_photo' not in st.session_state:
    st.session_state['processed_photo'] = None
if 'final_4x6_image' not in st.session_state:
    st.session_state['final_4x6_image'] = None
app_password = st.sidebar.text_input("請輸入內部密碼解鎖系統", type="password")
if app_password != st.secrets["APP_PASSWORD"]:
    st.warning("🔒 這是環久內部專用系統，請在左側輸入正確密碼以解鎖功能。擅自盜用必將追究")
    st.stop()
# --- 1. 配置區域 (恢復最安全的 st.secrets 做法) ---
try:
    # 讓 Streamlit 從雲端安全金庫讀取 Key，程式碼中不再出現明碼
    # remove.bg API 已於 2026-12-01 停止服務，改用 Leonardo.Ai（同一個去背模型）
    LEONARDO_API_KEY = st.secrets["LEONARDO_API_KEY"]
except:
    LEONARDO_API_KEY = ""
LEONARDO_URL = "https://cloud.leonardo.ai/api/rest/v2/generationssync"
TARGET_WIDTH_PX = 413
TARGET_HEIGHT_PX = 531
CANVAS_WIDTH = 1800
CANVAS_HEIGHT = 1200
st.title("🇹🇼 環久大頭照證件照極速與列印系統V10.2")
st.info(
    "功能：生成標準大頭照，並自動排版為 4x6 吋列印檔。\n\n"
    "**操作步驟:**\n"
    "1. 調正頭部與框選範圍 -> 2. 調亮度去背 (可核對輔助線) -> 3. 選擇排版下載列印檔。\n"
)
def generate_4x6_layout(single_photo, layout_type):
    canvas = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), "WHITE")
    
    if layout_type == "2inch":
        photo_w, photo_h = single_photo.size 
        margin_x = 30
        margin_y = 49 
        gap_x = 30
        gap_y = 40
        for row in range(2):
            for col in range(4):
                x = margin_x + col * (photo_w + gap_x)
                y = margin_y + row * (photo_h + gap_y)
                canvas.paste(single_photo, (x, y))
                
    elif layout_type == "1inch":
        target_1inch_w = 295
        target_1inch_h = 413
        photo_1inch = single_photo.resize((target_1inch_w, target_1inch_h), Image.Resampling.LANCZOS)
        photo_w, photo_h = photo_1inch.size
        margin_x = 83
        margin_y = 147 
        gap_x = 40
        gap_y = 80
        for row in range(2):
            for col in range(5):
                x = margin_x + col * (photo_w + gap_x)
                y = margin_y + row * (photo_h + gap_y)
                canvas.paste(photo_1inch, (x, y))
    return canvas
uploaded_file = st.file_uploader("請上傳員工照片 (JPG, JPEG, PNG)", type=["jpg", "jpeg", "png"])
if uploaded_file is not None:
    img_raw = Image.open(uploaded_file)
    if img_raw.mode in ('RGBA', 'LA') or (img_raw.mode == 'P' and 'transparency' in img_raw.info):
        bg = Image.new('RGB', img_raw.size, (255, 255, 255))
        bg.paste(img_raw, (0, 0), img_raw.convert('RGBA'))
        original_image = bg
    else:
        original_image = img_raw.convert('RGB')
    
    st.write("### ✂️ 第一步：校正頭部傾斜與框選範圍")
    st.warning("💡 **請務必先拉動下方滑桿將頭部轉正，轉正後再畫紅框裁切。**")
    
    angle = st.slider("🔄 旋轉角度 (若頭部歪斜，請先微調此拉桿調正)", -30.0, 30.0, 0.0, 0.5)
    
    img_np = np.array(original_image)
    h, w = img_np.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    
    cos = np.abs(M[0, 0])
    sin = np.abs(M[0, 1])
    new_w = int((h * sin) + (w * cos))
    new_h = int((h * cos) + (w * sin))
    
    M[0, 2] += (new_w / 2) - center[0]
    M[1, 2] += (new_h / 2) - center[1]
    
    rotated_np = cv2.warpAffine(img_np, M, (new_w, new_h), borderValue=(255, 255, 255))
    rotated_image = Image.fromarray(rotated_np)
    st.write("請拖拉紅色框線，圈選最大頭部比例（請將肩膀切在框外）：")
    dynamic_key = f"main_cropper_{angle}"
    
    cropped_image = st_cropper(
        rotated_image, 
        aspect_ratio=(35, 45), 
        box_color='#FF0000',
        return_type='image',
        key=dynamic_key 
    )
    st.write("### ☀️ 第二步：調整亮度與核對頭部比例")
    
    brightness = st.slider("調整照片亮度", 0.5, 2.0, 1.1, 0.1)
    enhancer = ImageEnhance.Brightness(cropped_image)
    final_preview = enhancer.enhance(brightness)
    def add_passport_guidelines(img):
        guide_img = img.copy()
        draw = ImageDraw.Draw(guide_img)
        w, h = guide_img.size
        
        top_margin = int(h * (0.4 / 4.5)) 
        max_h = int(h * (3.6 / 4.5))
        max_w = int(w * 0.72) 
        max_x0 = (w - max_w) // 2
        draw.ellipse([max_x0, top_margin, max_x0 + max_w, top_margin + max_h], outline="red", width=3)
        
        min_h = int(h * (3.2 / 4.5))
        min_w = int(w * 0.62)
        min_x0 = (w - min_w) // 2
        draw.ellipse([min_x0, top_margin, min_x0 + min_w, top_margin + min_h], outline="#00FF00", width=3)
        
        center_x = w // 2
        for y in range(0, h, 10):
            draw.line([(center_x, y), (center_x, y+5)], fill="gray", width=1)
            
        return guide_img
    col_preview, col_action = st.columns([1, 1])
    
    with col_preview:
        show_guide = st.checkbox("👁️ 顯示護照頭圍輔助線", value=True)
        display_img = add_passport_guidelines(final_preview) if show_guide else final_preview
        
        st.image(display_img, caption="最終範圍與亮度預覽", width=250)
        
        if show_guide:
            st.markdown(
                "<span style='color:red'>■ 紅圈：頭頂到下巴不得大於 3.6cm</span><br>"
                "<span style='color:#00FF00'>■ 綠圈：頭頂到下巴不得小於 3.2cm</span>", 
                unsafe_allow_html=True
            )
    with col_action:
        st.write("確認預覽的範圍無誤後，即可點擊按鈕生成標準單張大頭照。")
        st.write("*(之後即可進行 4x6 吋列印排版)*")
        process_btn = st.button("🚀 確認裁切並去背換白底", use_container_width=True)
    if process_btn:
        st.session_state['final_4x6_image'] = None
        
        if not LEONARDO_API_KEY:
            st.error("❌ 找不到金鑰，請確認 Streamlit Secrets 中設定了 `LEONARDO_API_KEY`！")
        else:
            with st.spinner("正在進行去背，請稍候 (約 2-5 秒)..."):
                try:
                    img_byte_arr = io.BytesIO()
                    final_preview.save(img_byte_arr, format='PNG')
                    img_b64 = base64.b64encode(img_byte_arr.getvalue()).decode("ascii")
                    payload = {
                        "model": "remove-bg",
                        "public": False,     # 不公開
                        "ephemeral": True,   # 不存進 Leonardo 圖庫
                        "base64": True,      # 直接回傳圖片內容
                        "parameters": {
                            "size": "auto",
                            "type": "auto",
                            "format": "png",
                            "guidances": {
                                "image_reference": [
                                    {"image": {"type": "BASE64", "data": img_b64}}
                                ]
                            },
                        },
                    }
                    resp = requests.post(
                        LEONARDO_URL,
                        headers={
                            "accept": "application/json",
                            "authorization": f"Bearer {LEONARDO_API_KEY}",
                            "content-type": "application/json",
                        },
                        json=payload,
                        timeout=120,
                    )
                    try:
                        body = resp.json()
                    except ValueError:
                        body = {}
                    # Leonardo 出錯時有時回傳的是一個清單（list），統一整理成 {"errors": [...]}
                    if isinstance(body, list):
                        body = {"errors": body}
                    elif not isinstance(body, dict):
                        body = {}
                    # 成功時 Leonardo 會把結果包在 generateSync 裡面，拆開來
                    if isinstance(body.get("generateSync"), dict):
                        body = body["generateSync"]
                    if resp.ok and "errors" not in body and body.get("results"):
                        result = body["results"][0]
                        if result.get("dataB64"):
                            out_bytes = base64.b64decode(result["dataB64"])
                        elif result.get("url"):
                            out_bytes = requests.get(result["url"], timeout=120).content
                        else:
                            out_bytes = None
                    else:
                        out_bytes = None
                    if out_bytes:
                        transparent_image = Image.open(io.BytesIO(out_bytes)).convert("RGBA")
                        white_bg = Image.new("RGBA", transparent_image.size, "WHITE")
                        white_bg.paste(transparent_image, (0, 0), transparent_image)
                        final_rgb_image = white_bg.convert("RGB")
                        final_image = final_rgb_image.resize((TARGET_WIDTH_PX, TARGET_HEIGHT_PX), Image.Resampling.LANCZOS)
                        st.session_state['processed_photo'] = final_image
                        st.success("🎉 單張大頭照去背成功！請儲存並繼續下方步驟。")
                        
                        st.subheader("✅ 最終成果 (單張 3.5×4.5cm)")
                        col_result1, col_result2 = st.columns([1, 1])
                        with col_result1:
                            st.image(final_image, width=300)
                        
                        with col_result2:
                            st.write("規格詳情：")
                            st.write(f"- 尺寸: 3.5x4.5 cm")
                            st.write(f"- 解析度: 300 DPI ({TARGET_WIDTH_PX}x{TARGET_HEIGHT_PX}px)")
                            st.write("- 背景: 純白 (#FFFFFF)")

                        # 單張下載：預設白底 JPG，同時保留 PNG
                        single_base = uploaded_file.name.split('.')[0]

                        jpg_byte_arr = io.BytesIO()
                        final_image.save(jpg_byte_arr, format='JPEG', quality=95, dpi=(300, 300))

                        png_byte_arr = io.BytesIO()
                        final_image.save(png_byte_arr, format='PNG', dpi=(300, 300))

                        col_dl_jpg, col_dl_png = st.columns(2)
                        with col_dl_jpg:
                            st.download_button(
                                label="📥 下載單張大頭照 (JPG)",
                                data=jpg_byte_arr.getvalue(),
                                file_name=f"Taiwan_ID_Photo_Single_{single_base}.jpg",
                                mime="image/jpeg",
                                use_container_width=True
                            )
                        with col_dl_png:
                            st.download_button(
                                label="📥 下載單張大頭照 (PNG)",
                                data=png_byte_arr.getvalue(),
                                file_name=f"Taiwan_ID_Photo_Single_{single_base}.png",
                                mime="image/png",
                                use_container_width=True
                            )
                    else:
                        st.error(f"❌ 去背 API 錯誤: HTTP {resp.status_code}")
                        errs = body.get("errors") or []
                        err = errs[0] if errs else {}
                        if isinstance(err, dict) and (err.get("message") or err.get("extensions")):
                            ext = err.get("extensions") or {}
                            st.error(f"{ext.get('code', '')}：{err.get('message', '')}")
                        # 一併顯示原始回應，方便判斷問題
                        st.code(resp.text[:800])
                except Exception as e:
                    st.error(f"❌ 發生錯誤: {str(e)}")
# --- 3. 4x6 列印排版區域 ---
st.markdown("---")
if st.session_state['processed_photo'] is not None:
    st.subheader("🖨️ 第三步：生成 4x6 吋列印排版檔")
    st.write("請選擇需要的列印樣式，系統將自動將上方的標準照排版在 4x6 吋畫布上：")
    
    layout_option = st.radio(
        "選擇排版樣式",
        ["2吋證件照 (8張/頁, 適合身分證/居留證)", "1吋大頭照 (10張/頁)"],
        index=0
    )
    
    current_layout_type = "2inch" if "2吋" in layout_option else "1inch"
    filename_suffix = "2Inch_x8" if current_layout_type == "2inch" else "1Inch_x10"
    if st.button("🖼️ 生成 4x6 列印檔預覽", use_container_width=True):
        with st.spinner("正在自動排版 4x6 吋檔案..."):
            layout_image = generate_4x6_layout(st.session_state['processed_photo'], current_layout_type)
            st.session_state['final_4x6_image'] = layout_image
    if st.session_state['final_4x6_image'] is not None:
        st.write("### ✅ 4x6 吋排版預覽")
        st.image(st.session_state['final_4x6_image'], caption="此為 4x6 吋實體比例預覽 (縮圖)", use_container_width=True)
        
        if current_layout_type == "2inch":
            st.info("排版規格：4x2 共 8 張。每張大小：標準 2吋 (3.5x4.5cm)。適合身分證、居留證、護照。")
        else:
            st.info("排版規格：5x2 共 10 張。每張大小：標準 1吋 (約 2.5x3.5cm)。適合一般證照。")
        final_4x6_byte_arr = io.BytesIO()
        st.session_state['final_4x6_image'].save(final_4x6_byte_arr, format='JPEG', quality=95, dpi=(300, 300))
        
        orig_filename = uploaded_file.name.split('.')[0] if uploaded_file else "Photo"
        st.download_button(
            label=f"📥 下載 4x6 吋列印檔 (JPG) - {layout_option.split(' ')[0]}",
            data=final_4x6_byte_arr.getvalue(),
            file_name=f"Standard_4X6_{filename_suffix}_{orig_filename}.jpg",
            mime="image/jpeg",
            use_container_width=True
        )
else:
    st.subheader("🖨️ 第三步：生成 4x6 吋列印排版檔")
    st.info("👋 請先完成上方「第一步」與「第二步」，生成單張大頭照後，此處將自動開啟排版功能。")
st.markdown("---")
st.markdown("© 2026 環久國際開發有限公司人力文件處理系統 | V10.2")
