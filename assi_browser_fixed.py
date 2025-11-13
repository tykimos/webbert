#!/usr/bin/env python3

import sys
import os
import json
import base64
from datetime import datetime
from PyQt6.QtCore import QUrl, Qt, QTimer, pyqtSignal, QThread, pyqtSlot
from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QPushButton, QLineEdit, QToolBar, QTextEdit,
                             QSplitter, QLabel, QScrollArea, QFrame)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtGui import QAction, QKeySequence, QTextCursor, QFont, QColor, QTextCharFormat, QTextBlockFormat
from openai import OpenAI
import queue


class AIAssistant(QThread):
    """AI Assistant thread for processing requests."""
    
    response_ready = pyqtSignal(str)
    highlight_element = pyqtSignal(str)
    
    def __init__(self, api_key):
        super().__init__()
        self.client = OpenAI(api_key=api_key)
        self.request_queue = queue.Queue()
        self.running = True
        self.conversation_history = []
        
    def run(self):
        """Process AI requests."""
        while self.running:
            try:
                request_type, data = self.request_queue.get(timeout=1)
                
                if request_type == "analyze_page":
                    response = self.analyze_page(data["title"], data["url"], data["content"])
                elif request_type == "chat":
                    response = self.process_chat(data["message"], data["context"])
                elif request_type == "analyze_image":
                    response = self.analyze_screenshot(data["screenshot"], data["url"])
                else:
                    response = "뭔가 이상한데?"
                    
                self.response_ready.emit(response)
                
            except queue.Empty:
                continue
            except Exception as e:
                self.response_ready.emit(f"오류: {str(e)}")
                
    def analyze_page(self, title, url, content):
        """Analyze current page content."""
        try:
            max_content = content[:2000] if len(content) > 2000 else content
            
            prompt = f"""You are WebBeart (웹베어트), a friendly AI assistant.
            User is on: {title} ({url})
            
            Give a VERY BRIEF, casual comment in Korean using 반말. Max 1 sentence.
            Example: "오, 구글이네! 뭐 찾고 있어?" """
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=100
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"분석 실패: {str(e)}"
            
    def process_chat(self, message, context):
        """Process chat message from user."""
        try:
            self.conversation_history.append({"role": "user", "content": message})
            
            if len(self.conversation_history) > 10:
                self.conversation_history = self.conversation_history[-10:]
            
            # Check if user is asking about location of elements
            if any(word in message.lower() for word in ['어디', '위치', '찾']):
                element_info = self.find_element_selector(message, context)
                if element_info:
                    self.highlight_element.emit(element_info['selector'])
                    return element_info['response']
            
            prompt = f"""You are WebBeart (웹베어트), a friendly AI assistant in a browser.
            Current page: {context[:500] if context else '페이지 없음'}
            
            User: {message}
            
            Reply in Korean using 반말, like a close friend. Be very brief and casual.
            Keep responses under 2 sentences."""
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=150
            )
            
            answer = response.choices[0].message.content
            self.conversation_history.append({"role": "assistant", "content": answer})
            
            return answer
            
        except Exception as e:
            return f"실패: {str(e)}"
            
    def analyze_screenshot(self, screenshot_base64, url):
        """Analyze page screenshot using vision model."""
        try:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "이 화면 보고 한마디 해줘. 반말로 짧게."},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{screenshot_base64}"
                            }
                        }
                    ]
                }],
                max_tokens=100
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"화면 분석 실패: {str(e)}"
            
    def find_element_selector(self, message, context):
        """Find appropriate CSS selector based on user's question."""
        message_lower = message.lower()
        
        # Common element mappings
        element_map = {
            '로그인': ['button[class*="login"]', 'button[class*="Login"]', 'a[href*="login"]', 'a[href*="signin"]', 
                      'button:contains("로그인")', 'button:contains("Login")', 'input[type="submit"][value*="로그인"]',
                      '[class*="login-btn"]', '[id*="login"]'],
            '회원가입': ['button[class*="signup"]', 'button[class*="register"]', 'a[href*="signup"]', 
                       'a[href*="register"]', 'button:contains("회원가입")', '[class*="signup"]'],
            '검색': ['input[type="search"]', 'input[class*="search"]', 'input[placeholder*="검색"]',
                    'button[class*="search"]', '[class*="search-btn"]', '[id*="search"]'],
            '메뉴': ['button[class*="menu"]', '[class*="hamburger"]', '[class*="nav-toggle"]',
                    'nav', '[class*="navigation"]'],
            '장바구니': ['button[class*="cart"]', 'a[href*="cart"]', '[class*="shopping-cart"]',
                      '[class*="basket"]'],
            '구매': ['button[class*="buy"]', 'button[class*="purchase"]', 'button:contains("구매")',
                    'button:contains("Buy")', '[class*="buy-btn"]'],
            '다음': ['button[class*="next"]', 'a[class*="next"]', 'button:contains("다음")',
                    'button:contains("Next")', '[class*="next-btn"]'],
            '이전': ['button[class*="prev"]', 'a[class*="prev"]', 'button:contains("이전")',
                    'button:contains("Previous")', '[class*="prev-btn"]'],
            '홈': ['a[href="/"]', 'a[class*="home"]', '[class*="logo"]', 'a[href*="home"]'],
            '제출': ['button[type="submit"]', 'input[type="submit"]', 'button:contains("제출")',
                    'button:contains("Submit")']
        }
        
        # Find matching element type
        for key, selectors in element_map.items():
            if key in message_lower:
                # Try selectors in order of likelihood
                primary_selector = selectors[0]
                fallback_selectors = ', '.join(selectors[:3])
                
                return {
                    'selector': fallback_selectors,
                    'response': f"{key} 버튼 위치 표시했어! 보라색으로 반짝이는 거 보이지?"
                }
        
        # Generic button search if specific type not found
        if '버튼' in message_lower:
            return {
                'selector': 'button, input[type="button"], input[type="submit"], a[class*="btn"]',
                'response': "버튼들 표시했어! 보라색으로 반짝이는 거 확인해봐!"
            }
        
        return None
            
    def add_request(self, request_type, data):
        """Add a request to the queue."""
        self.request_queue.put((request_type, data))
        
    def stop(self):
        """Stop the AI thread."""
        self.running = False


class CustomWebPage(QWebEnginePage):
    """Custom web page to capture content."""
    
    content_ready = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
    def get_page_content(self):
        """Extract text content from the page."""
        self.toPlainText(self._handle_content)
        
    def _handle_content(self, content):
        """Handle extracted content."""
        self.content_ready.emit(content)
        
    def highlight_element(self, selector):
        """Highlight an element on the page."""
        js_code = f"""
        (function() {{
            // Remove previous highlights and overlays
            document.querySelectorAll('.webbeart-highlight, .webbeart-overlay').forEach(el => {{
                el.remove();
            }});
            
            // Add highlight style if not exists
            if (!document.getElementById('webbeart-style')) {{
                const style = document.createElement('style');
                style.id = 'webbeart-style';
                style.innerHTML = `
                    .webbeart-overlay {{
                        position: absolute;
                        background: rgba(102, 126, 234, 0.2);
                        border: 3px solid #667eea;
                        border-radius: 8px;
                        pointer-events: none;
                        z-index: 10000;
                        animation: webbeart-pulse 2s ease-in-out infinite;
                        box-shadow: 0 0 20px rgba(102, 126, 234, 0.5);
                    }}
                    .webbeart-overlay::after {{
                        content: '🎯';
                        position: absolute;
                        top: -30px;
                        left: 50%;
                        transform: translateX(-50%);
                        font-size: 24px;
                        animation: webbeart-bounce 1s ease-in-out infinite;
                    }}
                    @keyframes webbeart-pulse {{
                        0%, 100% {{ 
                            background: rgba(102, 126, 234, 0.2);
                            border-color: #667eea;
                        }}
                        50% {{ 
                            background: rgba(255, 107, 107, 0.2);
                            border-color: #ff6b6b;
                        }}
                    }}
                    @keyframes webbeart-bounce {{
                        0%, 100% {{ transform: translateX(-50%) translateY(0); }}
                        50% {{ transform: translateX(-50%) translateY(-10px); }}
                    }}
                `;
                document.head.appendChild(style);
            }}
            
            // Try multiple selectors
            const selectors = '{selector}'.split(',').map(s => s.trim());
            let found = false;
            
            for (const sel of selectors) {{
                try {{
                    // Handle :contains pseudo-selector manually
                    let elements;
                    if (sel.includes(':contains')) {{
                        const match = sel.match(/(.*?):contains\(["'](.*?)["']\)/);
                        if (match) {{
                            const baseSelector = match[1] || '*';
                            const text = match[2];
                            elements = Array.from(document.querySelectorAll(baseSelector)).filter(el => 
                                el.textContent.includes(text)
                            );
                        }} else {{
                            elements = document.querySelectorAll(sel);
                        }}
                    }} else {{
                        elements = document.querySelectorAll(sel);
                    }}
                    
                    if (elements.length > 0) {{
                        elements.forEach((el, index) => {{
                            if (index < 3) {{ // Limit to first 3 matches
                                const rect = el.getBoundingClientRect();
                                const overlay = document.createElement('div');
                                overlay.className = 'webbeart-overlay';
                                overlay.style.left = (rect.left + window.scrollX) + 'px';
                                overlay.style.top = (rect.top + window.scrollY) + 'px';
                                overlay.style.width = rect.width + 'px';
                                overlay.style.height = rect.height + 'px';
                                document.body.appendChild(overlay);
                                
                                // Add click handler to remove overlay
                                setTimeout(() => {{
                                    overlay.addEventListener('click', () => overlay.remove());
                                    overlay.style.pointerEvents = 'auto';
                                }}, 100);
                                
                                found = true;
                            }}
                        }});
                        
                        // Scroll to first element
                        if (elements.length > 0) {{
                            elements[0].scrollIntoView({{behavior: 'smooth', block: 'center'}});
                        }}
                        
                        if (found) break;
                    }}
                }} catch(e) {{
                    console.log('Selector failed:', sel, e);
                }}
            }}
            
            // Auto-remove overlays after 10 seconds
            setTimeout(() => {{
                document.querySelectorAll('.webbeart-overlay').forEach(el => {{
                    el.style.opacity = '0';
                    el.style.transition = 'opacity 0.5s';
                    setTimeout(() => el.remove(), 500);
                }});
            }}, 10000);
            
            return found;
        }})();
        """
        self.runJavaScript(js_code)


class ChatWidget(QWidget):
    """Custom chat widget with ChatGPT-style message rendering."""
    
    def __init__(self):
        super().__init__()
        self.setStyleSheet("""
            QWidget {
                background-color: #ffffff;
            }
        """)
        
        # Main layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Scroll area for messages
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: #ffffff;
            }
            QScrollBar:vertical {
                width: 6px;
                background: #f0f0f0;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: #c0c0c0;
                border-radius: 3px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background: #a0a0a0;
            }
        """)
        
        # Container for messages
        self.message_container = QWidget()
        self.message_layout = QVBoxLayout(self.message_container)
        self.message_layout.setContentsMargins(15, 15, 15, 15)
        self.message_layout.setSpacing(15)
        self.message_layout.addStretch()
        
        scroll_area.setWidget(self.message_container)
        layout.addWidget(scroll_area)
        
        self.scroll_area = scroll_area
        
        # Add initial message
        self.add_ai_message("안녕! 나는 웹베어트야 👋\n뭐 도와줄까?")
        
    def add_user_message(self, text):
        """Add user message with ChatGPT-style bubble."""
        # User message container with right alignment
        msg_widget = QWidget()
        msg_layout = QHBoxLayout(msg_widget)
        msg_layout.setContentsMargins(50, 0, 0, 0)
        msg_layout.addStretch()
        
        # Message bubble
        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setStyleSheet("""
            QLabel {
                background-color: #f0f0f0;
                color: #2d3748;
                padding: 12px 16px;
                border-radius: 18px;
                font-size: 14px;
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                line-height: 1.4;
            }
        """)
        bubble.setMaximumWidth(280)
        
        msg_layout.addWidget(bubble)
        
        # Add to layout
        self.message_layout.insertWidget(self.message_layout.count() - 1, msg_widget)
        
        # Scroll to bottom
        QTimer.singleShot(10, self.scroll_to_bottom)
        
    def add_ai_message(self, text):
        """Add AI message without bubble (ChatGPT style)."""
        # AI message text directly without container
        message = QLabel(text)
        message.setWordWrap(True)
        message.setStyleSheet("""
            QLabel {
                color: #374151;
                font-size: 14px;
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                line-height: 1.5;
                padding: 0;
                margin-left: 0;
            }
        """)
        message.setMaximumWidth(300)
        
        # Add to layout
        self.message_layout.insertWidget(self.message_layout.count() - 1, message)
        
        # Scroll to bottom
        QTimer.singleShot(10, self.scroll_to_bottom)
        
    def scroll_to_bottom(self):
        """Scroll to bottom of chat."""
        scrollbar = self.scroll_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())


class AssiBrowser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("웹베어트 브라우저")
        self.setGeometry(100, 100, 1400, 800)
        
        # Set application style
        self.setStyleSheet("""
            QMainWindow {
                background-color: #ffffff;
            }
            QToolBar {
                background-color: #ffffff;
                border: none;
                border-bottom: 1px solid #e2e8f0;
                padding: 5px;
            }
        """)
        
        # Initialize AI Assistant
        api_key = os.getenv("OPENAI_API_KEY", "YOUR_API_KEY_HERE")
        self.ai_assistant = AIAssistant(api_key)
        self.ai_assistant.response_ready.connect(self.handle_ai_response)
        self.ai_assistant.highlight_element.connect(self.highlight_on_page)
        self.ai_assistant.start()
        
        # Setup UI
        self.setup_ui()
        self.setup_toolbar()
        self.setup_shortcuts()
        
        # Load homepage
        self.go_home()
        
        # Current page info
        self.current_url = ""
        self.current_title = ""
        self.current_content = ""
        
    def setup_ui(self):
        """Initialize the main UI with browser and AI panel."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #e2e8f0;
                width: 1px;
            }
        """)
        main_layout.addWidget(splitter)
        
        # Left panel - Browser
        browser_widget = QWidget()
        browser_layout = QVBoxLayout(browser_widget)
        browser_layout.setContentsMargins(0, 0, 0, 0)
        
        # Web view
        self.web_page = CustomWebPage()
        self.web_page.content_ready.connect(self.on_content_ready)
        
        self.browser = QWebEngineView()
        self.browser.setPage(self.web_page)
        self.browser.urlChanged.connect(self.update_url)
        self.browser.loadFinished.connect(self.on_load_finished)
        self.browser.titleChanged.connect(self.on_title_changed)
        browser_layout.addWidget(self.browser)
        
        splitter.addWidget(browser_widget)
        
        # Right panel - Chat
        chat_panel = QWidget()
        chat_panel.setMinimumWidth(350)
        chat_panel.setMaximumWidth(400)
        chat_panel.setStyleSheet("""
            QWidget {
                background-color: #f9fafb;
                border-left: 1px solid #e2e8f0;
            }
        """)
        chat_layout = QVBoxLayout(chat_panel)
        chat_layout.setContentsMargins(10, 10, 10, 10)
        chat_layout.setSpacing(10)
        
        # Chat widget
        self.chat_widget = ChatWidget()
        chat_layout.addWidget(self.chat_widget)
        
        # Chat input
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("메시지 입력...")
        self.chat_input.returnPressed.connect(self.send_chat_message)
        self.chat_input.setStyleSheet("""
            QLineEdit {
                padding: 12px;
                border: 2px solid #e2e8f0;
                border-radius: 20px;
                font-size: 14px;
                background-color: white;
            }
            QLineEdit:focus {
                border-color: #6366f1;
            }
        """)
        chat_layout.addWidget(self.chat_input)
        
        splitter.addWidget(chat_panel)
        splitter.setSizes([1000, 400])
        
    def setup_toolbar(self):
        """Setup the browser toolbar."""
        toolbar = QToolBar()
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        
        # Navigation buttons
        nav_style = """
            QPushButton {
                background-color: #f7fafc;
                border: 1px solid #e2e8f0;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 16px;
                margin: 0 2px;
            }
            QPushButton:hover {
                background-color: #edf2f7;
            }
            QPushButton:disabled {
                color: #cbd5e0;
            }
        """
        
        # Back button
        self.back_btn = QPushButton("◀")
        self.back_btn.setStyleSheet(nav_style)
        self.back_btn.clicked.connect(self.go_back)
        toolbar.addWidget(self.back_btn)
        
        # Forward button
        self.forward_btn = QPushButton("▶")
        self.forward_btn.setStyleSheet(nav_style)
        self.forward_btn.clicked.connect(self.go_forward)
        toolbar.addWidget(self.forward_btn)
        
        # Reload button
        self.reload_btn = QPushButton("⟳")
        self.reload_btn.setStyleSheet(nav_style)
        self.reload_btn.clicked.connect(self.reload_page)
        toolbar.addWidget(self.reload_btn)
        
        # Home button
        self.home_btn = QPushButton("🏠")
        self.home_btn.setStyleSheet(nav_style)
        self.home_btn.clicked.connect(self.go_home)
        toolbar.addWidget(self.home_btn)
        
        # URL bar
        self.url_bar = QLineEdit()
        self.url_bar.returnPressed.connect(self.navigate)
        self.url_bar.setStyleSheet("""
            QLineEdit {
                padding: 10px;
                border: 2px solid #e2e8f0;
                border-radius: 8px;
                font-size: 14px;
                background-color: #f7fafc;
                margin: 0 10px;
            }
            QLineEdit:focus {
                border-color: #6366f1;
                background-color: white;
            }
        """)
        toolbar.addWidget(self.url_bar)
        
    def setup_shortcuts(self):
        """Setup keyboard shortcuts."""
        reload_action = QAction(self)
        reload_action.setShortcut(QKeySequence("F5"))
        reload_action.triggered.connect(self.reload_page)
        self.addAction(reload_action)
        
    def navigate(self):
        """Navigate to URL from URL bar."""
        url = self.url_bar.text()
        if url:
            if not url.startswith(('http://', 'https://')):
                if '.' in url and ' ' not in url:
                    url = 'https://' + url
                else:
                    url = f'https://www.google.com/search?q={url.replace(" ", "+")}'
            self.browser.setUrl(QUrl(url))
            
    def go_back(self):
        self.browser.back()
        
    def go_forward(self):
        self.browser.forward()
        
    def reload_page(self):
        self.browser.reload()
        
    def go_home(self):
        self.browser.setUrl(QUrl("https://www.google.com"))
        
    def update_url(self, url):
        """Update URL bar and current URL."""
        self.current_url = url.toString()
        self.url_bar.setText(self.current_url)
        
    def on_title_changed(self, title):
        """Update current title."""
        self.current_title = title
        self.setWindowTitle(f"{title} - 웹베어트")
        
    def on_load_finished(self, success):
        """Handle page load completion."""
        if success:
            # Update navigation buttons
            self.back_btn.setEnabled(self.browser.history().canGoBack())
            self.forward_btn.setEnabled(self.browser.history().canGoForward())
            
            # Get page content
            self.web_page.get_page_content()
            
            # Auto-analyze
            if self.current_url and "google.com" not in self.current_url:
                QTimer.singleShot(2000, self.analyze_current_page)
                
    def on_content_ready(self, content):
        """Handle extracted page content."""
        self.current_content = content[:5000]
        
    def analyze_current_page(self):
        """Request AI analysis of current page."""
        if self.current_url and self.current_url != "about:blank":
            self.ai_assistant.add_request("analyze_page", {
                "title": self.current_title,
                "url": self.current_url,
                "content": self.current_content
            })
            
    def analyze_screenshot(self):
        """Take screenshot and analyze with vision model."""
        self.browser.grab().save("/tmp/browser_screenshot.png")
        
        try:
            with open("/tmp/browser_screenshot.png", "rb") as f:
                screenshot_base64 = base64.b64encode(f.read()).decode()
                
            self.ai_assistant.add_request("analyze_image", {
                "screenshot": screenshot_base64,
                "url": self.current_url
            })
        except Exception as e:
            self.chat_widget.add_ai_message(f"스크린샷 실패: {str(e)}")
            
    def send_chat_message(self):
        """Send chat message to AI."""
        message = self.chat_input.text().strip()
        if not message:
            return
            
        # Add user message to chat
        self.chat_widget.add_user_message(message)
        self.chat_input.clear()
        
        # Check for search command
        if "검색" in message or "찾아" in message:
            search_query = message.replace("검색해줘", "").replace("검색해", "").replace("찾아줘", "").replace("찾아", "").strip()
            
            if search_query:
                search_url = f"https://www.google.com/search?q={search_query.replace(' ', '+')}"
                self.browser.setUrl(QUrl(search_url))
                self.chat_widget.add_ai_message(f"'{search_query}' 구글에서 검색할게!")
                return
        
        # Check for navigation
        for site, url in [("네이버", "https://www.naver.com"), ("유튜브", "https://www.youtube.com")]:
            if site in message:
                self.browser.setUrl(QUrl(url))
                self.chat_widget.add_ai_message(f"오케이, {site} 갈게!")
                return
        
        # Check for screenshot
        if "화면" in message and ("분석" in message or "봐" in message):
            self.analyze_screenshot()
            self.chat_widget.add_ai_message("화면 분석중...")
            return
            
        # Check for highlight
        if "표시" in message or "하이라이트" in message:
            if "버튼" in message:
                self.web_page.highlight_element("button")
                self.chat_widget.add_ai_message("버튼들 표시했어!")
                return
            elif "링크" in message:
                self.web_page.highlight_element("a")
                self.chat_widget.add_ai_message("링크들 표시했어!")
                return
        
        # Send to AI
        self.ai_assistant.add_request("chat", {
            "message": message,
            "context": f"URL: {self.current_url}\nTitle: {self.current_title}"
        })
        
    def handle_ai_response(self, response):
        """Handle AI response."""
        self.chat_widget.add_ai_message(response)
        
    def highlight_on_page(self, selector):
        """Highlight element on page."""
        self.web_page.highlight_element(selector)
            
    def closeEvent(self, event):
        """Clean up when closing."""
        self.ai_assistant.stop()
        self.ai_assistant.wait()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("웹베어트")
    
    browser = AssiBrowser()
    browser.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()