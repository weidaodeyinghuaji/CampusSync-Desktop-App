from __future__ import annotations

import base64
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

try:
    from rapidocr_onnxruntime import RapidOCR
except ImportError:
    RapidOCR = None


class OcrService:
    LANGUAGE_MAP = {
        "zh": "chi_sim",
        "en": "eng",
        "mixed": "chi_sim+eng",
    }
    PROVIDER_MODEL_MAP = {
        "openai": "gpt-4o-mini",
        "tongyi": "qwen-vl-max-latest",
        "zhipu": "glm-4v-plus",
    }
    TESSERACT_WINGET_ID = "UB-Mannheim.TesseractOCR"

    def __init__(
        self,
        engine: str = "local",
        language: str = "mixed",
        cloud_api_url: str = "",
        cloud_api_key: str = "",
        cloud_provider: str = "openai",
        cloud_model: str = "",
    ) -> None:
        self.engine = engine
        self.language = language
        self.cloud_api_url = cloud_api_url
        self.cloud_api_key = cloud_api_key
        self.cloud_provider = cloud_provider
        self.cloud_model = cloud_model

    def preprocess(self, image_path: Path) -> list[Image.Image]:
        if image_path.suffix.lower() == ".pdf":
            raise RuntimeError("当前版本暂不支持 PDF OCR，请先转为 PNG/JPG 后识别。")
        image = self._read_image(image_path)
        variants = self._build_preprocess_variants(image)
        if not variants:
            raise RuntimeError("OCR 预处理失败，请重试。")
        return [Image.fromarray(variant) for variant in variants]

    def recognize_text(self, image_path: Path, progress_callback: callable[[int], None] | None = None) -> str:
        if self.engine == "windows_native":
            return self._recognize_with_windows_native(image_path)
        if self.engine == "cloud_vision":
            return self._recognize_with_cloud(image_path)
        if self.engine == "auto":
            return self._recognize_with_auto(image_path, progress_callback)
        return self._recognize_with_tesseract(image_path, progress_callback)

    def _recognize_with_auto(self, image_path: Path, progress_callback: callable[[int], None] | None = None) -> str:
        errors: list[str] = []
        recognizers: list[tuple[str, callable[[], str]]] = [
            ("local", lambda: self._recognize_with_tesseract(image_path, progress_callback)),
        ]
        if os.name == "nt":
            recognizers.append(("windows_native", lambda: self._recognize_with_windows_native(image_path)))
        for _, recognizer in recognizers:
            try:
                text = recognizer().strip()
            except RuntimeError as error:
                errors.append(str(error))
                continue
            if text:
                return text
        if errors:
            unique_errors = list(dict.fromkeys(errors))
            raise RuntimeError("自动 OCR 失败：" + "；".join(unique_errors))
        raise RuntimeError("自动 OCR 未识别到文本，请更换更清晰的课表截图后重试。")

    def _recognize_with_tesseract(self, image_path: Path, progress_callback: callable[[int], None] | None = None) -> str:
        # Fallback to local python OCR using RapidOCR (replaces tesseract)
        return self._recognize_with_local_python_ocr(image_path, progress_callback)

    def _recognize_with_local_python_ocr(self, image_path: Path, progress_callback: callable[[int], None] | None = None) -> str:
        if RapidOCR is None:
            raise RuntimeError("未安装 rapidocr_onnxruntime，请在虚拟环境中安装以使用本地 Python OCR。")
            
        if progress_callback: progress_callback(10)
        images = self.preprocess(image_path)
        if progress_callback: progress_callback(30)
        best_text = ""
        best_score = -1
        
        try:
            ocr = RapidOCR()
            total_images = len(images)
            for idx, image in enumerate(images):
                if progress_callback: progress_callback(30 + int(60 * (idx / total_images)))
                # Convert PIL image to numpy array for RapidOCR (needs BGR format)
                img_array = np.array(image)
                if len(img_array.shape) == 2:
                    img_array = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)
                elif img_array.shape[2] == 4:
                    img_array = cv2.cvtColor(img_array, cv2.COLOR_BGRA2BGR)
                elif img_array.shape[2] == 3 and not hasattr(image, 'mode'): # Usually RGB -> BGR
                    pass
                
                result = self._extract_ocr_result(ocr(img_array))
                
                if not result:
                    continue
                    
                # 尝试进行表格结构化解析
                boxes = []
                for item in result:
                    box = self._normalize_ocr_box(item)
                    if box is not None:
                        boxes.append(box)
                if not boxes:
                    continue
                for b in boxes:
                    b['x_center'] = (min(p[0] for p in b['coords']) + max(p[0] for p in b['coords']))/2
                    b['y_center'] = (min(p[1] for p in b['coords']) + max(p[1] for p in b['coords']))/2
                    
                weekdays = ['一', '二', '三', '四', '五', '六', '日', '天']
                col_headers = []
                for b in boxes:
                    for wd in weekdays:
                        if f'星期{wd}' in b['text'] or f'周{wd}' in b['text']:
                            col_headers.append((wd, b['x_center']))
                            break
                            
                if len(col_headers) >= 3:
                    table_json = self._parse_table_to_json(boxes, col_headers, weekdays)
                    if table_json:
                        score = self._score_text(table_json) + 10000  # 表格解析优先级最高
                        if score > best_score:
                            best_text = table_json
                            best_score = score
                        continue
                    
                lines = [item["text"] for item in boxes]
                text = "\n".join(lines)
                normalized = self._normalize_ocr_text(text)
                score = self._score_text(normalized)
                
                if score > best_score:
                    best_text = normalized
                    best_score = score
            if progress_callback: progress_callback(100)
        except Exception as error:
            raise RuntimeError(f"本地 Python OCR 失败：{str(error)}。") from error
            
        if not best_text.strip():
            raise RuntimeError("本地 OCR 未识别到文本，请更换更清晰的课表截图后重试。")
            
        return best_text

    @staticmethod
    def _extract_ocr_result(output: object) -> list[Any] | None:
        if isinstance(output, tuple):
            if not output:
                return None
            result = output[0]
        else:
            result = output
        return result if isinstance(result, list) else None

    @staticmethod
    def _normalize_ocr_box(item: object) -> dict[str, Any] | None:
        if isinstance(item, dict):
            coords = item.get("coords") or item.get("box") or item.get("points")
            text = str(item.get("text") or "").strip()
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            coords = item[0]
            text = str(item[1] or "").strip()
        else:
            return None
        if not text or not isinstance(coords, (list, tuple)) or not coords:
            return None
        normalized_coords: list[tuple[float, float]] = []
        for point in coords:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                return None
            normalized_coords.append((float(point[0]), float(point[1])))
        return {"text": text, "coords": normalized_coords}

    def _configure_tesseract_command(self) -> None:
        command = shutil.which("tesseract")
        if command:
            pytesseract.pytesseract.tesseract_cmd = command
            return
        if os.name != "nt":
            return
            
        import winreg
        for hkey in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hkey, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Tesseract-OCR") as key:
                    uninstall_string, _ = winreg.QueryValueEx(key, "UninstallString")
                    if uninstall_string:
                        exe_path = Path(uninstall_string.strip('"')).parent / "tesseract.exe"
                        if exe_path.exists():
                            pytesseract.pytesseract.tesseract_cmd = str(exe_path)
                            return
            except OSError:
                continue
                
        local_candidates = [
            Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
            Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
            Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
            Path("D:/Program Files/Tesseract-OCR/tesseract.exe"),
            Path("D:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
        ]
        for candidate in local_candidates:
            if candidate.exists():
                pytesseract.pytesseract.tesseract_cmd = str(candidate)
                return

    def _read_image(self, image_path: Path) -> np.ndarray:
        payload = np.fromfile(str(image_path), dtype=np.uint8)
        image = cv2.imdecode(payload, cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"无法读取图片文件：{image_path}")
        return image

    def _build_preprocess_variants(self, image: np.ndarray) -> list[np.ndarray]:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        scaled = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        denoised = cv2.bilateralFilter(scaled, 5, 75, 75)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        contrast = clahe.apply(denoised)
        _, otsu = cv2.threshold(contrast, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        adaptive = cv2.adaptiveThreshold(
            contrast,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            11,
        )
        deskewed = self._deskew(otsu)
        variants = [otsu, adaptive, deskewed, contrast]
        return self._deduplicate_variants(variants)

    def _deskew(self, image: np.ndarray) -> np.ndarray:
        coords = np.column_stack(np.where(image < 250))
        if len(coords) < 20:
            return image
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = 90 + angle
        if abs(angle) < 0.2:
            return image
        height, width = image.shape[:2]
        center = (width // 2, height // 2)
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(
            image,
            matrix,
            (width, height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

    def _deduplicate_variants(self, variants: list[np.ndarray]) -> list[np.ndarray]:
        unique_variants: list[np.ndarray] = []
        seen_signatures: set[bytes] = set()
        for variant in variants:
            signature = variant.tobytes()
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            unique_variants.append(variant)
        return unique_variants

    def _normalize_ocr_text(self, text: str) -> str:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return "\n".join(lines)

    def _score_text(self, text: str) -> int:
        if not text:
            return 0
        meaningful_chars = sum(1 for char in text if "\u4e00" <= char <= "\u9fff" or char.isalnum())
        line_bonus = len([line for line in text.splitlines() if line.strip()]) * 5
        return meaningful_chars + line_bonus

    def _parse_table_to_json(self, boxes: list[dict[str, Any]], col_headers: list[tuple[str, float]], weekdays: list[str]) -> str:
        import re
        col_headers.sort(key=lambda x: x[1])
        row_headers = []
        
        if len(col_headers) >= 2:
            col_width = col_headers[1][1] - col_headers[0][1]
        else:
            col_width = 200
        left_bound = col_headers[0][1] - col_width * 0.6
        
        for b in boxes:
            if b['x_center'] < left_bound:
                m = re.search(r'(?:第?([一二三四五六七八九十百]+|\d+)节?|^\d+$)', b['text'])
                if m:
                    val = m.group(1) or b['text']
                    row_headers.append((val, b['y_center']))
                    
        if not row_headers:
            return ""
            
        row_headers.sort(key=lambda x: x[1])
        
        if len(row_headers) >= 2:
            row_height = row_headers[1][1] - row_headers[0][1]
        else:
            row_height = 50
        top_bound = row_headers[0][1] - row_height * 0.6
        
        grid: dict[str, dict[int, list[dict[str, Any]]]] = {}
        for b in boxes:
            if b['y_center'] < top_bound: continue
            if b['x_center'] < left_bound: continue
            
            best_col = min(col_headers, key=lambda c: abs(c[1] - b['x_center']))[0]
            best_row_idx = 1
            min_dist = float('inf')
            for i, rh in enumerate(row_headers):
                dist = abs(rh[1] - b['y_center'])
                if dist < min_dist:
                    min_dist = dist
                    best_row_idx = i + 1
                    
            if best_col not in grid: grid[best_col] = {}
            if best_row_idx not in grid[best_col]: grid[best_col][best_row_idx] = []
            grid[best_col][best_row_idx].append(b)
            
        courses_json = []
        for wd in weekdays:
            if wd not in grid: continue
            periods = sorted(grid[wd].keys())
            
            courses = []
            current_course = []
            for p in periods:
                texts = [b['text'] for b in sorted(grid[wd][p], key=lambda b: b['y_center'])]
                first_char = texts[0][0] if texts else ''
                
                is_new = False
                if first_char and first_char not in '([{（【':
                    is_new = True
                    
                if is_new and current_course:
                    courses.append(current_course)
                    current_course = []
                current_course.append((p, texts))
                
            if current_course:
                courses.append(current_course)
                
            for c in courses:
                start_p = c[0][0]
                end_p = c[-1][0]
                all_texts = []
                for p, txts in c: all_texts.extend(txts)
                if not all_texts:
                    continue
                    
                weeks, location = "", ""
                m = re.match(r'^[(（]([^,，]+)[,，]?(.*?)[)）]?$', all_texts[-1])
                if m and any(char.isdigit() for char in m.group(1)):
                    weeks = m.group(1).strip()
                    location = m.group(2).strip()
                    all_texts.pop()
                elif m and not any(char.isdigit() for char in m.group(1)) and not m.group(2):
                    # 比如 '(4)' 的情况是符合的，但如果是 '(冯策,乔萍萍,尹立元）' 则 group(1) 没数字
                    pass
                else:
                    # 也可能是只有周次 '(4)' 这种格式，再单独处理下
                    m_single = re.match(r'^[(（]([0-9\-]+)[)）]?$', all_texts[-1])
                    if m_single:
                        weeks = m_single.group(1).strip()
                        all_texts.pop()
                
                name = " ".join(all_texts)
                teacher = ""
                # 如果没有匹配到地点，但最后一项像是一个括号包裹的内容且没有数字（如纯教师名字），提取出来
                if not location:
                    m_teacher_only = re.match(r'^[(（]([^()（）0-9A-Za-z\-.,，]+)[)）]?$', all_texts[-1])
                    if m_teacher_only:
                        teacher = m_teacher_only.group(1).strip()
                        all_texts.pop()
                        name = " ".join(all_texts)
                
                if not teacher:
                    m_teacher = re.search(r'[(（]([^()（）0-9A-Za-z\-.,，]+)[)）]?$', name)
                    if m_teacher:
                        teacher = m_teacher.group(1).strip()
                        name = name[:m_teacher.start()].strip()
                    else:
                        m_teacher2 = re.search(r'[(（]([^()（）0-9A-Za-z\-]+)[)）]?$', name)
                        if m_teacher2:
                            teacher = m_teacher2.group(1).strip()
                            name = name[:m_teacher2.start()].strip()
                    
                courses_json.append({
                    "name": name,
                    "weekday": f"周{wd}",
                    "start_period": start_p,
                    "end_period": end_p,
                    "location": location,
                    "teacher": teacher,
                    "weeks": weeks
                })
                
        if not courses_json:
            return ""
        return json.dumps({"courses": courses_json}, ensure_ascii=False)

    def _recognize_with_windows_native(self, image_path: Path) -> str:
        if os.name != "nt":
            raise RuntimeError("系统原生 OCR 仅支持 Windows。")
        language_map = {"zh": "zh-Hans", "en": "en-US", "mixed": "zh-Hans"}
        language_tag = language_map.get(self.language, "zh-Hans")
        script = (
            "$ErrorActionPreference='Stop'\n"
            "$OutputEncoding = [System.Text.Encoding]::UTF8\n"
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime\n"
            "[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] > $null\n"
            "[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime] > $null\n"
            "[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime] > $null\n"
            "[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] > $null\n"
            "[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime] > $null\n"
            "[Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime] > $null\n"
            "$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 })[0]\n"
            "function Await($operation, $resultType) {\n"
            "    $netTask = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))\n"
            "    $netTask.Wait()\n"
            "    return $netTask.Result\n"
            "}\n"
            "$path = @'\n"
            f"{str(image_path)}\n"
            "'@\n"
            "$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])\n"
            "$stream = Await ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])\n"
            "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])\n"
            "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])\n"
            f"$langTag = '{language_tag}'\n"
            "$engine = $null\n"
            "try {$language = [Windows.Globalization.Language]::new($langTag); $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)} catch {$engine = $null}\n"
            "if ($null -eq $engine) {$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}\n"
            "if ($null -eq $engine) { throw '无法初始化系统 OCR 引擎' }\n"
            "$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])\n"
            "Write-Output $result.Text\n"
        )
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            result = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            output = self._decode_subprocess_output(result.stdout).strip()
        except (subprocess.CalledProcessError, OSError) as error:
            raise RuntimeError("系统原生 OCR 调用失败，请改用本地 OCR 或云端 OCR。") from error
        if not output:
            raise RuntimeError("系统原生 OCR 未识别到文本，请更换清晰截图。")
        return output

    def _decode_subprocess_output(self, payload: bytes) -> str:
        for encoding in ("utf-8-sig", "utf-8", "gb18030", "cp936"):
            try:
                return payload.decode(encoding)
            except UnicodeDecodeError:
                continue
        return payload.decode("utf-8", errors="ignore")

    def _recognize_with_cloud(self, image_path: Path) -> str:
        endpoint = (self.cloud_api_url or os.getenv("CAMPUSSYNC_VISION_API_URL", "")).strip()
        api_key = (self.cloud_api_key or os.getenv("CAMPUSSYNC_VISION_API_KEY", "")).strip()
        model = self.cloud_model.strip() or self.PROVIDER_MODEL_MAP.get(self.cloud_provider, "")
        if not endpoint:
            raise RuntimeError("未配置云端 OCR 地址，请在设置页填写“云端OCR地址”。")
        if not api_key:
            raise RuntimeError("未配置云端 OCR 密钥，请在设置页填写“云端OCR密钥”。")
        if not model:
            raise RuntimeError("未配置云端 OCR 模型，请在设置页填写“云端模型”。")
        image_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "请识别这张大学课表图片，并严格返回 JSON。"
                                '格式为 {"courses":[{"name":"","weekday":"周一","start_period":1,"end_period":2,'
                                '"location":"","teacher":"","weeks":"1-16","odd_even":"all"}],'
                                '"raw_text":"可选原始文本"}。'
                                'weekday 必须写成“周一”到“周日”，odd_even 只能是 all/odd/even，'
                                "无法识别的字段填空字符串，不要输出 Markdown。"
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                        },
                    ],
                }
            ],
            "temperature": 0,
        }
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                raw = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError) as error:
            raise RuntimeError("云端 OCR 请求失败，请检查网络或接口配置。") from error
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        text = self._extract_cloud_text(parsed, raw)
        if not text:
            raise RuntimeError("云端 OCR 未返回有效文本。")
        return text

    def _extract_cloud_text(self, parsed: dict[str, Any], raw: str) -> str:
        text = ""
        if parsed.get("choices"):
            message = parsed["choices"][0].get("message", {})
            content = message.get("content", "")
            text = self._flatten_cloud_content(content)
        if not text and parsed.get("output") and isinstance(parsed["output"], dict):
            text = self._flatten_cloud_content(parsed["output"].get("text", ""))
        if not text:
            text = str(parsed.get("text", "")).strip() or raw.strip()
        structured = self._normalize_cloud_json_text(text)
        return structured or text

    def _flatten_cloud_content(self, content: Any) -> str:
        if isinstance(content, str):
            return content.strip()
        if not isinstance(content, list):
            return ""
        chunks: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = str(item.get("text") or item.get("content") or "").strip()
                if text:
                    chunks.append(text)
            elif isinstance(item, str):
                stripped = item.strip()
                if stripped:
                    chunks.append(stripped)
        return "\n".join(chunks).strip()

    def _normalize_cloud_json_text(self, text: str) -> str:
        candidate = self._extract_json_candidate(text)
        if not candidate:
            return ""
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            return ""
        if isinstance(payload, dict):
            courses = payload.get("courses") or payload.get("items") or payload.get("data") or []
        elif isinstance(payload, list):
            courses = payload
        else:
            courses = []
        lines: list[str] = []
        for entry in courses:
            if not isinstance(entry, dict):
                continue
            line = self._course_line_from_dict(entry)
            if line:
                lines.append(line)
        return "\n".join(lines).strip()

    def _extract_json_candidate(self, text: str) -> str:
        stripped = text.strip()
        if stripped.startswith("```"):
            stripped = stripped.strip("`").replace("json", "", 1).strip()
        start_positions = [index for index in (stripped.find("{"), stripped.find("[")) if index >= 0]
        if not start_positions:
            return ""
        start = min(start_positions)
        stack: list[str] = []
        closing_map = {"{": "}", "[": "]"}
        for index in range(start, len(stripped)):
            char = stripped[index]
            if char in closing_map:
                stack.append(closing_map[char])
            elif stack and char == stack[-1]:
                stack.pop()
                if not stack:
                    return stripped[start : index + 1]
        return stripped[start:]

    def _course_line_from_dict(self, data: dict[str, Any]) -> str:
        name = str(data.get("name") or data.get("course_name") or data.get("课程名") or "").strip()
        weekday = str(data.get("weekday") or data.get("星期") or "").strip()
        start_period = str(data.get("start_period") or data.get("开始节次") or "").strip()
        end_period = str(data.get("end_period") or data.get("结束节次") or "").strip()
        location = str(data.get("location") or data.get("地点") or "").strip()
        teacher = str(data.get("teacher") or data.get("教师") or "").strip()
        weeks = str(data.get("weeks") or data.get("周次") or "").strip()
        odd_even = str(data.get("odd_even") or data.get("单双周") or "").strip().lower()
        if not all([name, weekday, start_period, end_period]):
            return ""
        week_suffix = weeks or "1-16"
        if odd_even == "odd":
            week_suffix = f"{week_suffix}单周"
        elif odd_even == "even":
            week_suffix = f"{week_suffix}双周"
        return f"{name} {weekday} {start_period}-{end_period} {location or '待定'} {teacher or '待定'} {week_suffix}"

    @classmethod
    def install_tesseract_windows(cls) -> tuple[bool, str]:
        return False, "现已改用免安装的纯 Python OCR 引擎，不再需要下载安装外部程序。请直接点击“开始识别”即可使用本地 OCR！"
