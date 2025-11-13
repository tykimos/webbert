#!/usr/bin/env python3

import sys
import os
import json
import base64
from datetime import datetime
from PyQt6.QtCore import QUrl, Qt, QTimer, pyqtSignal, QThread, pyqtSlot
from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QPushButton, QLineEdit, QToolBar, QTextBrowser,
                             QSplitter, QLabel, QScrollArea, QFrame)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtGui import QAction, QKeySequence, QTextCursor, QPixmap, QImage, QFont, QColor
from openai import OpenAI
import asyncio
from threading import Thread
import queue


class AIAssistant(QThread):
    """AI Assistant thread for processing requests."""
    
    response_ready = pyqtSignal(str)
    highlight_element = pyqtSignal(str)  # Signal to highlight element on page
    
    def __init__(self, api_key):
        super().__init__()
        self.client = OpenAI(api_key=api_key)
        self.request_queue = queue.Queue()
        self.running = True
        self.conversation_history = []  # Store conversation history
        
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
                elif request_type == "search":
                    response = self.process_search(data["query"], data["context"])
                else:
                    response = "뭔가 이상한데?"
                    
                self.response_ready.emit(response)
                
            except queue.Empty:
                continue
            except Exception as e:
                self.response_ready.emit(f"앗, 오류가 생겼어: {str(e)}")
                
    def analyze_page(self, title, url, content):
        """Analyze current page content."""
        try:
            max_content = content[:2000] if len(content) > 2000 else content
            
            prompt = f"""You are WebBeart (웹베어트), a friendly AI assistant helping a Korean user browse the web.
            The user just landed on:
            Title: {title}
            URL: {url}
            
            Page content: {max_content}
            
            Give a VERY BRIEF, casual comment about this page in Korean using 반말.
            Be like a friend looking over their shoulder. Max 1-2 sentences.
            Example: "오, 구글이네! 뭐 찾고 있어?" or "여기 쇼핑 사이트구나. 뭐 살거야?"
            Don't be too detailed or formal."""
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=100
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"앗, 분석 중에 문제가 생겼어: {str(e)}"
            
    def process_chat(self, message, context):
        """Process chat message from user."""
        try:
            # Add to conversation history
            self.conversation_history.append({"role": "user", "content": message})
            
            # Keep only last 10 messages
            if len(self.conversation_history) > 10:
                self.conversation_history = self.conversation_history[-10:]
            
            # Build context with history
            history_text = "\n".join([f"{msg['role']}: {msg['content']}" for msg in self.conversation_history[-5:]])
            
            prompt = f"""You are WebBeart (웹베어트), a friendly AI assistant in a browser, talking to a Korean user.
            Current page: {context[:500] if context else '페이지 없음'}
            
            Recent conversation:
            {history_text}
            
            Reply in Korean using 반말, like a close friend. Be very brief and casual.
            If they ask about something on the page, answer based on context.
            If you need to point to something, you can say things like "저기 파란 버튼" or "위쪽에 있는 메뉴"
            Keep responses under 2 sentences unless really necessary."""
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=150
            )
            
            answer = response.choices[0].message.content
            self.conversation_history.append({"role": "assistant", "content": answer})
            
            return answer
            
        except Exception as e:
            return f"앗, 실패했어: {str(e)}"
            
    def process_search(self, query, context):
        """Process search query."""
        try:
            prompt = f"""You are WebBeart (웹베어트), helping a Korean user search.
            User wants to search for: {query}
            
            Reply in Korean using 반말. Be very brief.
            Just confirm you're searching for them.
            Example: "오케이, '{query}' 검색할게!" """
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=50
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"검색 실패: {str(e)}"
            
    def analyze_screenshot(self, screenshot_base64, url):
        """Analyze page screenshot using vision model."""
        try:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"이 웹페이지 보면서 친구처럼 간단하게 한두마디 해줘. 반말로 짧게."},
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
            // Remove previous highlights
            document.querySelectorAll('.webbeart-highlight').forEach(el => {{
                el.classList.remove('webbeart-highlight');
            }});
            
            // Add highlight style if not exists
            if (!document.getElementById('webbeart-style')) {{
                const style = document.createElement('style');
                style.id = 'webbeart-style';
                style.innerHTML = `
                    .webbeart-highlight {{
                        outline: 3px solid #667eea !important;
                        outline-offset: 2px !important;
                        animation: webbeart-pulse 2s ease-in-out infinite !important;
                        position: relative !important;
                    }}
                    @keyframes webbeart-pulse {{
                        0% {{ outline-color: #667eea; }}
                        50% {{ outline-color: #ff6b6b; }}
                        100% {{ outline-color: #667eea; }}
                    }}
                `;
                document.head.appendChild(style);
            }}
            
            // Highlight all matching elements
            const elements = document.querySelectorAll('{selector}');
            elements.forEach(el => {{
                el.classList.add('webbeart-highlight');
            }});
            
            // Scroll to first element
            if (elements.length > 0) {{
                elements[0].scrollIntoView({{behavior: 'smooth', block: 'center'}});
            }}
            
            return elements.length;
        }})();
        """
        self.runJavaScript(js_code)
        
    def search_in_page(self, query):
        """Search for text in the page."""
        js_code = f"""
        (function() {{
            const searchQuery = '{query}';
            window.find(searchQuery, false, false, true, false, true, false);
        }})();
        """
        self.runJavaScript(js_code)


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
                spacing: 10px;
            }
        """)
        
        # Initialize AI Assistant
        api_key = os.getenv("OPENAI_API_KEY", "YOUR_API_KEY_HERE")
        self.ai_assistant = AIAssistant(api_key)
        self.ai_assistant.response_ready.connect(self.handle_ai_response)
        self.ai_assistant.highlight_element.connect(self.highlight_on_page)
        self.ai_assistant.start()
        
        # Page analysis timer
        self.analysis_timer = QTimer()
        self.analysis_timer.timeout.connect(self.analyze_current_page)
        self.analysis_timer.start(30000)  # Analyze every 30 seconds
        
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
        central_widget.setStyleSheet("background-color: #ffffff;")
        self.setCentralWidget(central_widget)
        
        # Main horizontal layout
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create splitter for resizable panels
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
        browser_widget.setStyleSheet("background-color: white;")
        browser_layout = QVBoxLayout(browser_widget)
        browser_layout.setContentsMargins(0, 0, 0, 0)
        
        # Web view with custom page
        self.web_page = CustomWebPage()
        self.web_page.content_ready.connect(self.on_content_ready)
        
        self.browser = QWebEngineView()
        self.browser.setPage(self.web_page)
        self.browser.urlChanged.connect(self.update_url)
        self.browser.loadFinished.connect(self.on_load_finished)
        self.browser.titleChanged.connect(self.on_title_changed)
        browser_layout.addWidget(self.browser)
        
        splitter.addWidget(browser_widget)
        
        # Right panel - Chat only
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
        chat_layout.setContentsMargins(15, 15, 15, 15)
        chat_layout.setSpacing(10)
        
        # Chat history using QTextBrowser for better HTML support
        self.chat_history = QTextBrowser()
        self.chat_history.setOpenExternalLinks(False)
        self.chat_history.setStyleSheet("""
            QTextBrowser {
                background-color: #ffffff;
                border: none;
                border-radius: 12px;
                padding: 10px;
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                color: #2d3748;
            }
        """)
        
        # Initial message - simple HTML without complex styles
        initial_html = """
        <div style="margin: 10px 5px;">
            <span style="background-color: #5b5fcf; color: white; 
                   padding: 10px 14px; border-radius: 18px 18px 18px 4px; 
                   display: inline-block; font-size: 14px;">
                   안녕! 나는 웹베어트야 👋<br>뭐 도와줄까?
            </span>
        </div>
        """
        self.chat_history.setHtml(initial_html)
        chat_layout.addWidget(self.chat_history)
        
        # Chat input
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("메시지 입력...")
        self.chat_input.returnPressed.connect(self.send_chat_message)
        self.chat_input.setStyleSheet("""
            QLineEdit {
                padding: 12px 16px;
                border: 2px solid #e2e8f0;
                border-radius: 20px;
                font-size: 14px;
                background-color: white;
            }
            QLineEdit:focus {
                border-color: #667eea;
                outline: none;
            }
        """)
        chat_layout.addWidget(self.chat_input)
        
        splitter.addWidget(chat_panel)
        
        # Set initial splitter sizes
        splitter.setSizes([1000, 400])
        
    def setup_toolbar(self):
        """Setup the browser toolbar."""
        toolbar = QToolBar()
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        
        # Navigation buttons with modern style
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
                border-color: #cbd5e0;
            }
            QPushButton:pressed {
                background-color: #e2e8f0;
            }
            QPushButton:disabled {
                background-color: #f7fafc;
                color: #cbd5e0;
                border-color: #e2e8f0;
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
                padding: 10px 15px;
                border: 2px solid #e2e8f0;
                border-radius: 8px;
                font-size: 14px;
                background-color: #f7fafc;
                margin: 0 10px;
            }
            QLineEdit:focus {
                border-color: #667eea;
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
        
        quit_action = QAction(self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        self.addAction(quit_action)
        
        # Shortcut for screenshot analysis
        screenshot_action = QAction(self)
        screenshot_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        screenshot_action.triggered.connect(self.analyze_screenshot)
        self.addAction(screenshot_action)
        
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
            
            # Auto-analyze with slight delay
            QTimer.singleShot(2000, self.analyze_current_page)
                
    def on_content_ready(self, content):
        """Handle extracted page content."""
        self.current_content = content[:5000]  # Limit content size
        
    def analyze_current_page(self):
        """Request AI analysis of current page."""
        if self.current_url and self.current_url != "about:blank" and "google.com" not in self.current_url:
            self.ai_assistant.add_request("analyze_page", {
                "title": self.current_title,
                "url": self.current_url,
                "content": self.current_content
            })
            
    def analyze_screenshot(self):
        """Take screenshot and analyze with vision model."""
        # Capture screenshot
        self.browser.grab().save("/tmp/browser_screenshot.png")
        
        # Read and encode screenshot
        try:
            with open("/tmp/browser_screenshot.png", "rb") as f:
                screenshot_base64 = base64.b64encode(f.read()).decode()
                
            self.ai_assistant.add_request("analyze_image", {
                "screenshot": screenshot_base64,
                "url": self.current_url
            })
        except Exception as e:
            self.add_ai_message(f"스크린샷 실패: {str(e)}")
            
    def send_chat_message(self):
        """Send chat message to AI."""
        message = self.chat_input.text().strip()
        if not message:
            return
            
        # Add user message to chat
        self.add_user_message(message)
        self.chat_input.clear()
        
        # Check for search command
        if "검색" in message or "찾아" in message:
            # Extract search query
            search_query = message.replace("검색해줘", "").replace("검색해", "").replace("찾아줘", "").replace("찾아", "").strip()
            
            if search_query:
                # Perform search in Google
                search_url = f"https://www.google.com/search?q={search_query.replace(' ', '+')}"
                self.browser.setUrl(QUrl(search_url))
                self.add_ai_message(f"'{search_query}' 구글에서 검색할게!")
                return
        
        # Check for navigation commands
        if any(word in message for word in ["이동", "가자", "보여줘", "가줘", "열어"]):
            # Extract potential URL or search term
            for word in ["네이버", "구글", "유튜브", "인스타", "페이스북", "트위터"]:
                if word in message:
                    sites = {
                        "네이버": "https://www.naver.com",
                        "구글": "https://www.google.com",
                        "유튜브": "https://www.youtube.com",
                        "인스타": "https://www.instagram.com",
                        "페이스북": "https://www.facebook.com",
                        "트위터": "https://www.twitter.com"
                    }
                    self.browser.setUrl(QUrl(sites[word]))
                    self.add_ai_message(f"오케이, {word} 갈게!")
                    return
        
        # Check for screenshot request
        if "화면" in message and ("분석" in message or "봐" in message or "보여" in message):
            self.analyze_screenshot()
            self.add_ai_message("잠깐, 화면 볼게!")
            return
            
        # Check for highlight request
        if "표시" in message or "하이라이트" in message:
            if "버튼" in message:
                self.web_page.highlight_element("button, input[type='submit'], input[type='button']")
                self.add_ai_message("버튼들 표시했어! 보라색으로 반짝일거야")
                return
            elif "링크" in message:
                self.web_page.highlight_element("a")
                self.add_ai_message("링크들 표시했어! 보라색으로 반짝일거야")
                return
            elif "입력" in message or "텍스트" in message:
                self.web_page.highlight_element("input[type='text'], input[type='search'], textarea")
                self.add_ai_message("입력창들 표시했어!")
                return
            elif "이미지" in message or "사진" in message:
                self.web_page.highlight_element("img")
                self.add_ai_message("이미지들 표시했어!")
                return
        
        # Send to AI for processing
        self.ai_assistant.add_request("chat", {
            "message": message,
            "context": f"URL: {self.current_url}\nTitle: {self.current_title}\nContent: {self.current_content[:500]}"
        })
        
    def add_user_message(self, message):
        """Add user message to chat with proper bubble style."""
        # Escape HTML special characters in message
        message = message.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        # Simple append approach with inline styles
        html = f"""
        <div style="clear: both; text-align: right; margin: 10px 5px;">
            <span style="background-color: #e3e8ee !important; color: #000000 !important; 
                   padding: 10px 14px; border-radius: 18px 18px 4px 18px; 
                   display: inline-block; max-width: 70%; word-wrap: break-word; 
                   font-size: 14px; font-family: sans-serif;">{message}</span>
        </div>
        """
        
        # Append to chat
        cursor = self.chat_history.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertHtml(html)
        
        self.scroll_to_bottom()
        
    def add_ai_message(self, message):
        """Add AI message to chat with proper bubble style."""
        # Escape HTML special characters in message  
        message = message.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        # Simple append approach with inline styles
        html = f"""
        <div style="clear: both; text-align: left; margin: 10px 5px;">
            <span style="background-color: #5b5fcf !important; color: #ffffff !important; 
                   padding: 10px 14px; border-radius: 18px 18px 18px 4px; 
                   display: inline-block; max-width: 70%; word-wrap: break-word; 
                   font-size: 14px; font-family: sans-serif;">{message}</span>
        </div>
        """
        
        # Append to chat
        cursor = self.chat_history.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertHtml(html)
        
        self.scroll_to_bottom()
        
    def handle_ai_response(self, response):
        """Handle AI response."""
        self.add_ai_message(response)
        
    def highlight_on_page(self, selector):
        """Highlight element on page."""
        self.web_page.highlight_element(selector)
        
    def scroll_to_bottom(self):
        """Scroll chat to bottom."""
        scrollbar = self.chat_history.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
            
    def closeEvent(self, event):
        """Clean up when closing."""
        self.ai_assistant.stop()
        self.ai_assistant.wait()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("웹베어트")
    
    # Set application font
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    
    browser = AssiBrowser()
    browser.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()