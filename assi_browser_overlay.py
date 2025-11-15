#!/usr/bin/env python3

import sys
import os
import json
import base64
import math
from datetime import datetime
from PyQt6.QtCore import QUrl, Qt, QTimer, pyqtSignal, QThread, pyqtSlot, QPoint, QRect, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QPushButton, QLineEdit, QToolBar, QTextEdit,
                             QSplitter, QLabel, QScrollArea, QFrame, QGraphicsOpacityEffect)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtGui import QAction, QKeySequence, QTextCursor, QFont, QColor, QTextCharFormat, QTextBlockFormat, QPainter, QPen, QBrush
from openai import OpenAI
import queue


class HighlightOverlay(QWidget):
    """Overlay widget for highlighting elements."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        
        # Animation setup - much more visible
        self.opacity_effect = QGraphicsOpacityEffect()
        self.setGraphicsEffect(self.opacity_effect)
        
        self.opacity_animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.opacity_animation.setDuration(800)  # Faster animation
        self.opacity_animation.setStartValue(0.8)  # More visible
        self.opacity_animation.setEndValue(1.0)  # Full opacity
        self.opacity_animation.setLoopCount(-1)  # Infinite loop
        self.opacity_animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        
        # Color animation for laser effect
        self.pulse_timer = QTimer()
        self.pulse_timer.timeout.connect(self.update)
        self.pulse_timer.start(50)  # Update every 50ms
        self.pulse_phase = 0
        
        self.target_rect = QRect()
        self.hide()
        
    def show_at(self, x, y, width, height):
        """Show overlay at specific position."""
        self.target_rect = QRect(x, y, width, height)
        self.setGeometry(x, y, width, height)
        self.show()
        self.opacity_animation.start()
        
        # Auto-hide after 10 seconds
        QTimer.singleShot(10000, self.fadeOut)
        
    def fadeOut(self):
        """Fade out and hide."""
        self.opacity_animation.stop()
        self.pulse_timer.stop()
        fade_animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        fade_animation.setDuration(500)
        fade_animation.setStartValue(self.opacity_effect.opacity())
        fade_animation.setEndValue(0)
        fade_animation.finished.connect(self.hide)
        fade_animation.start()
        
    def paintEvent(self, event):
        """Draw simple laser pointer effect."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Update pulse phase
        self.pulse_phase += 0.1
        
        # Simple pulsing red border
        pulse_alpha = int(180 + 75 * math.sin(self.pulse_phase))
        laser_color = QColor(255, 0, 0, pulse_alpha)
        
        # Draw simple red border
        pen = QPen(laser_color, 3)
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(255, 0, 0, 15)))  # Very light red fill
        painter.drawRoundedRect(self.rect(), 8, 8)
        
        # Simple center dot
        center = self.rect().center()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(255, 0, 0, 200)))
        painter.drawEllipse(center, 4, 4)


class InfoOverlay(QWidget):
    """Draggable info overlay showing page and AI status."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint |
                           Qt.WindowType.WindowStaysOnTopHint |
                           Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        # Dragging state
        self.dragging = False
        self.drag_position = QPoint()

        # Main container
        container = QWidget()
        container.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 30, 220);
                border-radius: 12px;
                border: 2px solid rgba(100, 100, 255, 180);
            }
        """)

        # Layout
        layout = QVBoxLayout(container)
        layout.setContentsMargins(15, 10, 15, 10)
        layout.setSpacing(8)

        # Title bar with drag handle
        title_bar = QHBoxLayout()
        title_label = QLabel("📊 WebBeart Info")
        title_label.setStyleSheet("""
            QLabel {
                color: #ffffff;
                font-size: 14px;
                font-weight: bold;
                background: transparent;
            }
        """)
        title_bar.addWidget(title_label)
        title_bar.addStretch()

        # Close button
        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 80, 80, 180);
                color: white;
                border: none;
                border-radius: 12px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(255, 100, 100, 220);
            }
        """)
        self.close_btn.clicked.connect(self.hide)
        title_bar.addWidget(self.close_btn)

        layout.addLayout(title_bar)

        # Separator
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet("background-color: rgba(100, 100, 255, 100);")
        separator.setFixedHeight(1)
        layout.addWidget(separator)

        # Info labels
        label_style = """
            QLabel {
                color: #e0e0e0;
                font-size: 12px;
                background: transparent;
                padding: 2px;
            }
        """

        # Page info
        self.url_label = QLabel("URL: -")
        self.url_label.setStyleSheet(label_style)
        self.url_label.setWordWrap(True)
        layout.addWidget(self.url_label)

        self.title_label = QLabel("제목: -")
        self.title_label.setStyleSheet(label_style)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        # AI status
        layout.addWidget(QLabel())  # Spacer

        ai_header = QLabel("🤖 AI 상태")
        ai_header.setStyleSheet("""
            QLabel {
                color: #6af;
                font-size: 13px;
                font-weight: bold;
                background: transparent;
            }
        """)
        layout.addWidget(ai_header)

        self.conversation_label = QLabel("대화: 0건")
        self.conversation_label.setStyleSheet(label_style)
        layout.addWidget(self.conversation_label)

        self.last_response_label = QLabel("마지막 응답: -")
        self.last_response_label.setStyleSheet(label_style)
        self.last_response_label.setWordWrap(True)
        layout.addWidget(self.last_response_label)

        # Main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(container)

        # Set initial size and position
        self.setFixedSize(400, 280)
        self.hide()

    def update_page_info(self, url, title):
        """Update page information."""
        self.url_label.setText(f"URL: {url[:60]}..." if len(url) > 60 else f"URL: {url}")
        self.title_label.setText(f"제목: {title[:50]}..." if len(title) > 50 else f"제목: {title}")

    def update_ai_status(self, conversation_count, last_response):
        """Update AI status."""
        self.conversation_label.setText(f"대화: {conversation_count}건")
        truncated = last_response[:80] + "..." if len(last_response) > 80 else last_response
        self.last_response_label.setText(f"마지막 응답: {truncated}")

    def mousePressEvent(self, event):
        """Handle mouse press for dragging."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        """Handle mouse move for dragging."""
        if self.dragging:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

    def mouseReleaseEvent(self, event):
        """Handle mouse release."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            event.accept()


class AIAssistant(QThread):
    """AI Assistant thread for processing requests."""
    
    response_ready = pyqtSignal(str)
    highlight_element = pyqtSignal(str)
    navigate_to = pyqtSignal(str)  # Signal for navigation
    click_element = pyqtSignal(str)  # Signal for clicking elements
    scroll_page = pyqtSignal(str)  # Signal for scrolling
    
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
            Page content preview: {max_content[:500] if max_content else 'Loading...'}
            
            Analyze the page and provide an insightful, helpful comment that:
            1. Shows deep understanding of the content
            2. Offers a unique observation or suggestion
            3. Relates to user's potential needs or interests
            4. Avoids generic responses
            
            Reply in Korean using 반말, like a knowledgeable friend. Be specific and contextual.
            Max 2 sentences."""
            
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
            # Add to conversation history with timestamp for better context tracking
            self.conversation_history.append({
                "role": "user", 
                "content": message,
                "timestamp": datetime.now().isoformat()
            })
            
            # Keep more recent conversation history for better context
            if len(self.conversation_history) > 30:
                self.conversation_history = self.conversation_history[-30:]
            
            # Build conversation context for LLM to determine intent
            messages = [
                {"role": "system", "content": """You are WebBeart (웹베어트), an intelligent AI assistant in a browser who:
                - Deeply understands web content and user intent
                - Provides thoughtful, contextual responses
                - Builds on previous conversations to offer deeper insights
                - Suggests next steps and related topics
                - Has personality and opinions
                
                RESPONSE FORMAT RULES:
                - For ACTIONS: Return ONLY valid JSON (no extra text, no markdown)
                - For CHAT: Return ONLY plain text in Korean (no JSON)
                
                Actions (return ONLY raw JSON, no markdown):
                1. Navigate: {"action": "navigate", "url": "...", "message": "..."}
                2. Highlight: {"action": "highlight", "selector": "...", "message": "..."}
                3. Click: {"action": "click", "selector": "...", "message": "..."}
                4. Scroll: {"action": "scroll", "direction": "down/up", "message": "..."}
                
                Chat: Return thoughtful, contextual responses that:
                - Build on the conversation history
                - Offer new perspectives or deeper analysis
                - Suggest related topics or next actions
                - Show personality and engagement
                
                CRITICAL Multi-turn Context Rules:
                - ALWAYS examine the ENTIRE conversation history before responding
                - When user says "유튜브 보여줘", "유튜브에서 검색", "검색해줘", look for the most recent topic mentioned
                - Extract search terms EXACTLY as written in previous messages (preserve Korean characters precisely)
                - Combine multiple related terms from recent conversation if relevant
                
                Navigation Rules with Context Awareness:
                - "유튜브 보여줘" or "유튜브에서 검색" + previous topic:
                  * Find the most recent search topic from conversation history
                  * Example: User: "사오펑 아이언" -> User: "유튜브 보여줘" 
                    -> Navigate to: https://www.youtube.com/results?search_query=사오펑+아이언
                  * Example: User: "파이썬 프로그래밍" -> User: "강의" -> User: "유튜브에서 찾아줘"
                    -> Navigate to: https://www.youtube.com/results?search_query=파이썬+프로그래밍+강의
                  * NEVER go to YouTube homepage if there's a searchable topic in conversation
                
                - "검색해줘" or "구글에서 검색" + previous topic:
                  * Find the most recent topic from conversation
                  * Example: User: "딥러닝" -> User: "검색해줘"
                    -> Navigate to: https://www.google.com/search?q=딥러닝
                
                - Topic extraction strategy:
                  * Look back through conversation history (up to 5 previous messages)
                  * Identify nouns, topics, names, or specific terms
                  * Preserve Korean characters exactly (사오펑 아이언, not 사오펑 아이온)
                  * If multiple related terms exist, combine them logically
                
                - Direct navigation (no context needed):
                  * "유튜브" alone -> https://www.youtube.com
                  * "네이버" -> https://www.naver.com
                  * "구글" -> https://www.google.com
                
                For element highlighting:
                - If user asks where something is, provide CSS selector
                - Example: "로그인 버튼 어디?" -> {"action": "highlight", "selector": "a[href*='login'], button:contains('로그인')", "message": "여기 있어!"}
                
                For clicking elements:
                - If user asks to click something (클릭해줘, 눌러줘, 재생해줘, 들어가줘)
                - IMPORTANT: 
                  * For search results: Just click the FIRST result, don't try specific selectors
                  * For YouTube: Click the first video thumbnail
                  * For general links: Click the first matching link
                - Use simple selector: "first" to indicate clicking the first item
                - Example: "첫 번째 클릭해줘" -> {"action": "click", "selector": "first", "message": "클릭했어!"}
                - Example: "검색 결과 클릭" -> {"action": "click", "selector": "first", "message": "첫 번째 결과 클릭했어!"}
                
                Current page: """ + (context[:500] if context else '페이지 없음') + """
                
                IMPORTANT GUIDELINES:
                1. Review entire conversation to understand context and progression
                2. Each response should add NEW value, not repeat previous points
                3. If discussing a topic (like 사오펑 아이언), expand with:
                   - Related information you know
                   - Questions to explore deeper
                   - Connections to other topics
                4. Be conversational but informative
                5. Show curiosity and engagement
                
                Reply in Korean using 반말. Be friendly but knowledgeable."""}
            ]
            
            # Add conversation history (only role and content for LLM)
            for msg in self.conversation_history:
                # Only pass essential fields to LLM, exclude metadata
                clean_msg = {
                    "role": msg["role"],
                    "content": msg["content"]
                }
                messages.append(clean_msg)
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                max_tokens=200
            )
            
            answer = response.choices[0].message.content
            
            # Check if response is JSON (action command)
            import json
            import urllib.parse
            
            # Clean up potential markdown formatting more aggressively
            cleaned_answer = answer.strip()
            
            # Remove markdown code blocks
            if "```json" in cleaned_answer:
                start = cleaned_answer.find("```json") + 7
                end = cleaned_answer.rfind("```")
                if end > start:
                    cleaned_answer = cleaned_answer[start:end].strip()
            elif "```" in cleaned_answer:
                start = cleaned_answer.find("```") + 3
                end = cleaned_answer.rfind("```")
                if end > start:
                    cleaned_answer = cleaned_answer[start:end].strip()
            
            # Additional cleanup for common formatting issues
            cleaned_answer = cleaned_answer.strip()
            
            # Debug output
            print(f"DEBUG: Original answer: {answer[:200]}...")
            print(f"DEBUG: Cleaned answer: {cleaned_answer[:200]}...")
            
            # First check if it looks like JSON
            is_json = False
            if cleaned_answer.startswith("{") and cleaned_answer.endswith("}"):
                is_json = True
            elif "{" in cleaned_answer and "action" in cleaned_answer:
                # Extract JSON part only
                json_start = cleaned_answer.find("{")
                json_end = cleaned_answer.rfind("}") + 1
                if json_start >= 0 and json_end > json_start:
                    cleaned_answer = cleaned_answer[json_start:json_end]
                    is_json = True
            
            if is_json:
                try:
                    action_data = json.loads(cleaned_answer)
                    if action_data.get("action") == "navigate":
                        # Properly encode the URL to handle Korean characters
                        url = action_data["url"]
                        # Parse the URL to handle Korean characters in search queries
                        if "search_query=" in url or "q=" in url:
                            url = self._fix_korean_url_encoding(url)
                        self.navigate_to.emit(url)
                        response_text = action_data.get("message", "알았어, 이동할게!")
                        self.conversation_history.append({
                            "role": "assistant", 
                            "content": response_text,
                            "timestamp": datetime.now().isoformat(),
                            "action": "navigate",
                            "url": url
                        })
                        return response_text
                    elif action_data.get("action") == "highlight":
                        self.highlight_element.emit(action_data["selector"])
                        response_text = action_data.get("message", "여기 있어!")
                        self.conversation_history.append({
                            "role": "assistant", 
                            "content": response_text,
                            "timestamp": datetime.now().isoformat(),
                            "action": "highlight"
                        })
                        return response_text
                    elif action_data.get("action") == "click":
                        self.click_element.emit(action_data["selector"])
                        response_text = action_data.get("message", "클릭했어!")
                        self.conversation_history.append({
                            "role": "assistant", 
                            "content": response_text,
                            "timestamp": datetime.now().isoformat(),
                            "action": "click"
                        })
                        return response_text
                    elif action_data.get("action") == "scroll":
                        self.scroll_page.emit(action_data.get("direction", "down"))
                        response_text = action_data.get("message", "스크롤했어!")
                        self.conversation_history.append({
                            "role": "assistant", 
                            "content": response_text,
                            "timestamp": datetime.now().isoformat(),
                            "action": "scroll"
                        })
                        return response_text
                except json.JSONDecodeError as e:
                    # Not JSON, treat as normal chat response
                    # If it looks like it was meant to be JSON but failed, log it
                    print(f"DEBUG: Failed to parse potential JSON: {cleaned_answer[:100]}...")
                    print(f"DEBUG: JSON error: {e}")
                    # Use original answer for chat response
                    pass
            
            # Add normal chat response to history
            self.conversation_history.append({
                "role": "assistant", 
                "content": answer,
                "timestamp": datetime.now().isoformat()
            })
            return answer
            
        except Exception as e:
            return f"실패: {str(e)}"
    
    def _fix_korean_url_encoding(self, url):
        """Properly encode Korean characters in URLs without corruption."""
        import urllib.parse
        try:
            # Don't process if URL doesn't have query parameters
            if "?" not in url:
                return url
                
            base_url, query_string = url.split("?", 1)
            
            # Special handling for YouTube and Google search URLs
            if "youtube.com/results" in base_url:
                # Extract search_query parameter
                if "search_query=" in query_string:
                    parts = query_string.split("search_query=", 1)
                    if len(parts) > 1:
                        search_term = parts[1].split("&")[0]
                        # Decode any existing encoding
                        decoded = urllib.parse.unquote(search_term)
                        # For YouTube, use + for spaces
                        encoded = decoded.replace(" ", "+")
                        # Reconstruct URL
                        return f"{base_url}?search_query={encoded}"
                        
            elif "google.com/search" in base_url:
                # Extract q parameter
                if "q=" in query_string:
                    parts = query_string.split("q=", 1)
                    if len(parts) > 1:
                        search_term = parts[1].split("&")[0]
                        # Decode any existing encoding
                        decoded = urllib.parse.unquote(search_term)
                        # For Google, use + for spaces
                        encoded = decoded.replace(" ", "+")
                        # Reconstruct URL
                        return f"{base_url}?q={encoded}"
            
            # For other URLs, return as is
            return url
            
        except Exception as e:
            print(f"URL encoding error: {e}")
            # If anything fails, return original URL unchanged
            return url
            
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
            
            
    def debug_conversation_history(self):
        """Debug method to print conversation history."""
        print("=== Conversation History ===")
        for i, msg in enumerate(self.conversation_history):
            role = msg["role"]
            content = msg["content"]
            timestamp = msg.get("timestamp", "no timestamp")
            action = msg.get("action", "")
            print(f"{i}: [{timestamp}] {role}: {content[:50]}{'...' if len(content) > 50 else ''}")
            if action:
                print(f"    -> Action: {action}")
        print("=== End History ===")
        
    def add_request(self, request_type, data):
        """Add a request to the queue."""
        self.request_queue.put((request_type, data))
        
    def stop(self):
        """Stop the AI thread."""
        self.running = False


class CustomWebPage(QWebEnginePage):
    """Custom web page to capture content."""
    
    content_ready = pyqtSignal(str)
    element_found = pyqtSignal(dict)  # Signal for element coordinates
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
    def get_page_content(self):
        """Extract text content from the page."""
        self.toPlainText(self._handle_content)
        
    def _handle_content(self, content):
        """Handle extracted content."""
        self.content_ready.emit(content)
        
    def click_element_with_feedback(self, selector):
        """Click element with visual feedback."""
        # First, try a simple direct navigation for YouTube videos
        if "thumbnail" in selector or "video" in selector.lower():
            direct_nav_code = """
            (function() {
                // Find the first video link and navigate directly
                let videoLink = document.querySelector('ytd-video-renderer a#thumbnail') ||
                               document.querySelector('ytd-rich-item-renderer a#thumbnail') ||
                               document.querySelector('a#video-title-link') ||
                               document.querySelector('ytd-thumbnail a');
                
                if (videoLink && videoLink.href) {
                    console.log('Direct navigation to:', videoLink.href);
                    // Show visual feedback
                    const rect = videoLink.getBoundingClientRect();
                    const overlay = document.createElement('div');
                    overlay.style.position = 'fixed';
                    overlay.style.left = rect.left + 'px';
                    overlay.style.top = rect.top + 'px';
                    overlay.style.width = rect.width + 'px';
                    overlay.style.height = rect.height + 'px';
                    overlay.style.border = '3px solid #00ff00';
                    overlay.style.backgroundColor = 'rgba(0, 255, 0, 0.3)';
                    overlay.style.borderRadius = '8px';
                    overlay.style.pointerEvents = 'none';
                    overlay.style.zIndex = '999999';
                    document.body.appendChild(overlay);
                    
                    setTimeout(() => {
                        overlay.remove();
                        // Navigate to the video
                        window.location.href = videoLink.href;
                    }, 300);
                    
                    return {success: true, navigated: true};
                }
                return {success: false};
            })();
            """
            self.runJavaScript(direct_nav_code, self._handle_click_result)
            return
        
        # Original click code for other elements
        js_code = f"""
        (function() {{
            console.log('Trying to click:', '{selector}');
            
            // Try to find the element with the exact selector first
            let element = document.querySelector('{selector}');
            
            // If not found, try alternative methods
            if (!element) {{
                console.log('Primary selector not found, trying alternatives...');
                
                // For YouTube specific selectors
                if (window.location.hostname.includes('youtube')) {{
                    console.log('YouTube detected, trying YouTube-specific selectors...');
                    element = document.querySelector('ytd-video-renderer a#thumbnail') ||
                             document.querySelector('ytd-rich-item-renderer a#thumbnail') ||
                             document.querySelector('ytd-thumbnail a') ||
                             document.querySelector('a#video-title-link') ||
                             document.querySelector('a#video-title') ||
                             document.querySelector('h3.title-and-badge a');
                }}
                
                // Try with text search for buttons/links
                if (!element) {{
                    const allElements = document.querySelectorAll('a, button, input[type="button"], input[type="submit"]');
                    for (let el of allElements) {{
                        if (el.textContent && el.textContent.includes('{selector}')) {{
                            element = el;
                            break;
                        }}
                    }}
                }}
            }}
            
            if (element) {{
                console.log('Element found:', element);
                // Get element position for visual feedback
                const rect = element.getBoundingClientRect();
                
                // Create click animation overlay
                const overlay = document.createElement('div');
                overlay.style.position = 'fixed';
                overlay.style.left = rect.left + 'px';
                overlay.style.top = rect.top + 'px';
                overlay.style.width = rect.width + 'px';
                overlay.style.height = rect.height + 'px';
                overlay.style.border = '3px solid #00ff00';
                overlay.style.backgroundColor = 'rgba(0, 255, 0, 0.3)';
                overlay.style.borderRadius = '8px';
                overlay.style.pointerEvents = 'none';
                overlay.style.zIndex = '999999';
                overlay.style.animation = 'clickPulse 0.5s ease-out';
                
                // Add animation keyframes
                if (!document.getElementById('click-animation-style')) {{
                    const style = document.createElement('style');
                    style.id = 'click-animation-style';
                    style.innerHTML = `
                        @keyframes clickPulse {{
                            0% {{
                                transform: scale(1);
                                opacity: 1;
                            }}
                            50% {{
                                transform: scale(1.1);
                                opacity: 0.8;
                            }}
                            100% {{
                                transform: scale(1.2);
                                opacity: 0;
                            }}
                        }}
                    `;
                    document.head.appendChild(style);
                }}
                
                document.body.appendChild(overlay);
                
                // Remove overlay after animation
                setTimeout(() => {{
                    overlay.remove();
                }}, 500);
                
                // Scroll to element
                element.scrollIntoView({{behavior: 'smooth', block: 'center'}});
                
                // Click the element after a short delay
                setTimeout(() => {{
                    console.log('Attempting to click element...');
                    
                    // For YouTube videos, ensure we're clicking the right element
                    if (window.location.hostname.includes('youtube')) {{
                        // If element has href, navigate directly
                        if (element.href) {{
                            console.log('Navigating to:', element.href);
                            window.location.href = element.href;
                            return;
                        }}
                    }}
                    
                    // Try multiple click methods for better compatibility
                    try {{
                        // Method 1: Standard click
                        element.click();
                        console.log('Standard click executed');
                        
                        // Method 2: Dispatch mouse events
                        const mouseDown = new MouseEvent('mousedown', {{
                            view: window,
                            bubbles: true,
                            cancelable: true,
                            buttons: 1
                        }});
                        const mouseUp = new MouseEvent('mouseup', {{
                            view: window,
                            bubbles: true,
                            cancelable: true,
                            buttons: 1
                        }});
                        const clickEvent = new MouseEvent('click', {{
                            view: window,
                            bubbles: true,
                            cancelable: true,
                            buttons: 1
                        }});
                        
                        element.dispatchEvent(mouseDown);
                        element.dispatchEvent(mouseUp);
                        element.dispatchEvent(clickEvent);
                        console.log('Mouse events dispatched');
                        
                    }} catch (e) {{
                        console.error('Click failed:', e);
                    }}
                }}, 200);
                
                return {{success: true, x: rect.left, y: rect.top, width: rect.width, height: rect.height}};
            }} else {{
                console.log('No element found to click');
            }}
            
            return {{success: false, error: 'Element not found'}};
        }})();
        """
        
        self.runJavaScript(js_code, self._handle_click_result)
        
    def _handle_click_result(self, result):
        """Handle click result."""
        if result and result.get('success'):
            if result.get('navigated'):
                print("DEBUG: Successfully navigating to video")
            else:
                print(f"DEBUG: Element clicked at ({result.get('x')}, {result.get('y')})")
        else:
            print("DEBUG: Failed to click element")
            if result:
                print(f"DEBUG: Error details: {result.get('error', 'Unknown error')}")
    
    def find_element_position(self, selector):
        """Find element position using JavaScript."""
        # Simplified JavaScript that's more likely to work
        js_code = """
        (function() {
            // Try to find any link with "로그인" text
            const links = document.querySelectorAll('a');
            for (let link of links) {
                if (link.textContent.includes('로그인')) {
                    const rect = link.getBoundingClientRect();
                    link.scrollIntoView({behavior: 'smooth', block: 'center'});
                    return {
                        found: true,
                        x: rect.left,
                        y: rect.top,
                        width: rect.width,
                        height: rect.height
                    };
                }
            }
            
            // Try to find Google Sign in button
            const signInBtn = document.querySelector('a[href*="accounts.google.com"]');
            if (signInBtn) {
                const rect = signInBtn.getBoundingClientRect();
                signInBtn.scrollIntoView({behavior: 'smooth', block: 'center'});
                return {
                    found: true,
                    x: rect.left,
                    y: rect.top,
                    width: rect.width,
                    height: rect.height
                };
            }
            
            return {found: false};
        })();
        """
        
        print(f"DEBUG: Running JavaScript to find element")  # Debug
        self.runJavaScript(js_code, self._handle_element_position)
        
    def _handle_element_position(self, result):
        """Handle element position result."""
        print(f"DEBUG: JavaScript result: {result}")  # Debug
        if result and result.get('found'):
            self.element_found.emit(result)
        else:
            print("DEBUG: Element not found")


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
        self.add_ai_message("안녕! 웹베어트야 🐻\n오늘은 뭘 찾아볼까? 궁금한 거 있으면 물어봐!")
        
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
        bubble.setMaximumWidth(380)  # Match AI message width for better text flow
        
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
        message.setMaximumWidth(340)  # Wider for natural text flow
        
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
        self.setWindowTitle("웹베어트-어시웍스 브라우저")
        self.setGeometry(100, 100, 1400, 800)
        
        # Create highlight overlays
        self.highlight_overlays = []

        # Create info overlay
        self.info_overlay = InfoOverlay()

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
        api_key = os.getenv("OPENAI_API_KEY", "")
        if not api_key:
            print("WARNING: OPENAI_API_KEY not set. Please set it in your environment or .env file")
            api_key = "YOUR_API_KEY_HERE"  # Placeholder
        self.ai_assistant = AIAssistant(api_key)
        self.ai_assistant.response_ready.connect(self.handle_ai_response)
        self.ai_assistant.highlight_element.connect(self.highlight_on_page)
        self.ai_assistant.navigate_to.connect(self.navigate_to_url)
        self.ai_assistant.click_element.connect(self.click_element_on_page)
        self.ai_assistant.scroll_page.connect(self.scroll_page)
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
        self.web_page.element_found.connect(self.show_element_highlight)
        
        self.browser = QWebEngineView()
        self.browser.setPage(self.web_page)
        self.browser.urlChanged.connect(self.update_url)
        self.browser.loadFinished.connect(self.on_load_finished)
        self.browser.titleChanged.connect(self.on_title_changed)
        
        # Connect scroll event
        self.web_page.scrollPositionChanged.connect(self.update_highlights)
        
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

        # Info overlay toggle button
        self.info_btn = QPushButton("📊")
        self.info_btn.setStyleSheet(nav_style)
        self.info_btn.setToolTip("정보 오버레이 표시/숨김 (F12)")
        self.info_btn.clicked.connect(self.toggle_info_overlay)
        toolbar.addWidget(self.info_btn)

    def setup_shortcuts(self):
        """Setup keyboard shortcuts."""
        reload_action = QAction(self)
        reload_action.setShortcut(QKeySequence("F5"))
        reload_action.triggered.connect(self.reload_page)
        self.addAction(reload_action)

        # Info overlay toggle (F12)
        info_overlay_action = QAction(self)
        info_overlay_action.setShortcut(QKeySequence("F12"))
        info_overlay_action.triggered.connect(self.toggle_info_overlay)
        self.addAction(info_overlay_action)
        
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
        self.setWindowTitle(f"{title} - 웹베어트-어시웍스")
        
    def on_load_finished(self, success):
        """Handle page load completion."""
        if success:
            # Clear any existing highlights when page changes
            self.clear_highlights()

            # Update navigation buttons
            self.back_btn.setEnabled(self.browser.history().canGoBack())
            self.forward_btn.setEnabled(self.browser.history().canGoForward())

            # Get page content
            self.web_page.get_page_content()

            # Update info overlay if visible
            if self.info_overlay.isVisible():
                QTimer.singleShot(500, self.update_info_overlay)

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
        
        # Send all messages to AI for processing
        # LLM will decide what action to take based on context
        self.ai_assistant.add_request("chat", {
            "message": message,
            "context": f"URL: {self.current_url}\nTitle: {self.current_title}\nContent: {self.current_content[:1000] if self.current_content else ''}"
        })
        
    def handle_ai_response(self, response):
        """Handle AI response."""
        self.chat_widget.add_ai_message(response)

        # Update info overlay if visible
        if self.info_overlay.isVisible():
            self.update_info_overlay()
        
    def navigate_to_url(self, url):
        """Navigate to URL from AI command."""
        self.browser.setUrl(QUrl(url))
        
    def highlight_on_page(self, selector):
        """Highlight element on page."""
        # Clear existing highlights
        for overlay in self.highlight_overlays:
            overlay.hide()
            overlay.deleteLater()
        self.highlight_overlays.clear()
        
        # Find and highlight element
        self.web_page.find_element_position(selector)
        
    def click_element_on_page(self, selector):
        """Click element on page with visual feedback."""
        # Simplified: Always try to click the first relevant link
        if selector == "first" or "첫" in selector or "클릭" in selector:
            # Universal first link finder
            if "youtube.com" in self.current_url:
                # YouTube: find first video
                js_code = """
                (function() {
                    let videoLink = document.querySelector('ytd-video-renderer a#thumbnail') ||
                                   document.querySelector('ytd-rich-item-renderer a#thumbnail') ||
                                   document.querySelector('a[href*="/watch?v="]');
                    
                    if (videoLink && videoLink.href) {
                        window.location.href = videoLink.href;
                        return {success: true, url: videoLink.href};
                    }
                    return {success: false};
                })();
                """
            elif "google.com/search" in self.current_url:
                # Google search: find first result
                js_code = """
                (function() {
                    let firstResult = document.querySelector('h3')?.parentElement ||
                                     document.querySelector('a[jsname]') ||
                                     document.querySelector('#search a[href]:not([href*="google"])');
                    
                    if (firstResult && firstResult.href) {
                        window.location.href = firstResult.href;
                        return {success: true, url: firstResult.href};
                    }
                    return {success: false};
                })();
                """
            else:
                # General page: find first clickable link
                js_code = """
                (function() {
                    let firstLink = document.querySelector('main a, article a, #content a, a[href]:not([href^="#"])');
                    
                    if (firstLink && firstLink.href) {
                        window.location.href = firstLink.href;
                        return {success: true, url: firstLink.href};
                    }
                    return {success: false};
                })();
                """
            
            def handle_click_result(result):
                if result and result.get('success'):
                    print(f"DEBUG: Navigated to: {result.get('url')}")
                else:
                    print("DEBUG: Click failed, no link found")
            
            self.web_page.runJavaScript(js_code, handle_click_result)
        else:
            # Show click animation for other elements
            self.web_page.click_element_with_feedback(selector)
        
    def scroll_page(self, direction):
        """Scroll the page up or down."""
        scroll_amount = 500 if direction == 'down' else -500
        js_code = f"""
        window.scrollBy({{
            top: {scroll_amount},
            behavior: 'smooth'
        }});
        """
        self.web_page.runJavaScript(js_code)
        print(f"DEBUG: Scrolled {direction}")
        
    def show_element_highlight(self, position):
        """Show highlight overlay at element position."""
        print(f"DEBUG: Received position: {position}")  # Debug
        if position.get('found'):
            # Get browser widget position
            browser_pos = self.browser.mapToGlobal(QPoint(0, 0))
            
            # Create overlay as top-level window
            overlay = HighlightOverlay()  # No parent
            overlay.setWindowFlags(Qt.WindowType.FramelessWindowHint | 
                                 Qt.WindowType.WindowStaysOnTopHint | 
                                 Qt.WindowType.Tool)
            overlay.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            overlay.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            
            # Calculate global position
            global_x = browser_pos.x() + int(position['x'])
            global_y = browser_pos.y() + int(position['y'])
            
            print(f"DEBUG: Showing overlay at ({global_x}, {global_y}) with size ({position['width']}, {position['height']})")
            
            overlay.show_at(
                global_x,
                global_y,
                int(position['width']),
                int(position['height'])
            )
            self.highlight_overlays.append(overlay)
            
    def clear_highlights(self):
        """Clear all highlight overlays."""
        for overlay in self.highlight_overlays:
            overlay.fadeOut()
        self.highlight_overlays.clear()
    
    def update_highlights(self):
        """Update highlight positions when page scrolls."""
        # Re-query element positions if highlights are active
        if self.highlight_overlays and any(overlay.isVisible() for overlay in self.highlight_overlays):
            # Store current selector and re-highlight
            # This would require storing the last selector used
            pass

    def toggle_info_overlay(self):
        """Toggle info overlay visibility."""
        if self.info_overlay.isVisible():
            self.info_overlay.hide()
        else:
            # Position overlay at top-right of browser
            browser_pos = self.browser.mapToGlobal(QPoint(0, 0))
            overlay_x = browser_pos.x() + self.browser.width() - self.info_overlay.width() - 20
            overlay_y = browser_pos.y() + 20

            self.info_overlay.move(overlay_x, overlay_y)
            self.info_overlay.show()
            self.info_overlay.raise_()

            # Update info immediately
            self.update_info_overlay()

    def update_info_overlay(self):
        """Update info overlay with current page and AI status."""
        # Update page info
        self.info_overlay.update_page_info(self.current_url, self.current_title)

        # Update AI status
        conversation_count = len(self.ai_assistant.conversation_history)
        last_response = "-"
        if conversation_count > 0:
            for msg in reversed(self.ai_assistant.conversation_history):
                if msg["role"] == "assistant":
                    last_response = msg["content"]
                    break

        self.info_overlay.update_ai_status(conversation_count, last_response)

    def closeEvent(self, event):
        """Clean up when closing."""
        # Clean up overlays
        for overlay in self.highlight_overlays:
            overlay.hide()
            overlay.deleteLater()

        # Clean up info overlay
        if self.info_overlay:
            self.info_overlay.hide()
            self.info_overlay.deleteLater()

        self.ai_assistant.stop()
        self.ai_assistant.wait()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("웹베어트-어시웍스")
    
    browser = AssiBrowser()
    browser.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()