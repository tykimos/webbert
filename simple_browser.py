#!/usr/bin/env python3

import sys
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, 
                             QWidget, QPushButton, QLineEdit, QToolBar)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtGui import QAction, QKeySequence


class SimpleBrowser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simple Python Browser")
        self.setGeometry(100, 100, 1200, 800)
        
        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Create toolbar
        toolbar = QToolBar()
        self.addToolBar(toolbar)
        
        # Back button
        self.back_btn = QPushButton("◀")
        self.back_btn.clicked.connect(self.go_back)
        toolbar.addWidget(self.back_btn)
        
        # Forward button
        self.forward_btn = QPushButton("▶")
        self.forward_btn.clicked.connect(self.go_forward)
        toolbar.addWidget(self.forward_btn)
        
        # Reload button
        self.reload_btn = QPushButton("⟳")
        self.reload_btn.clicked.connect(self.reload_page)
        toolbar.addWidget(self.reload_btn)
        
        # Home button
        self.home_btn = QPushButton("🏠")
        self.home_btn.clicked.connect(self.go_home)
        toolbar.addWidget(self.home_btn)
        
        # URL bar
        self.url_bar = QLineEdit()
        self.url_bar.returnPressed.connect(self.navigate)
        toolbar.addWidget(self.url_bar)
        
        # Web view
        self.browser = QWebEngineView()
        self.browser.urlChanged.connect(self.update_url)
        self.browser.loadFinished.connect(self.on_load_finished)
        layout.addWidget(self.browser)
        
        # Set homepage
        self.go_home()
        
        # Setup shortcuts
        self.setup_shortcuts()
        
    def setup_shortcuts(self):
        # Reload shortcut (F5)
        reload_action = QAction(self)
        reload_action.setShortcut(QKeySequence("F5"))
        reload_action.triggered.connect(self.reload_page)
        self.addAction(reload_action)
        
        # Quit shortcut (Ctrl+Q)
        quit_action = QAction(self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        self.addAction(quit_action)
        
    def navigate(self):
        url = self.url_bar.text()
        if url:
            # Add protocol if missing
            if not url.startswith(('http://', 'https://')):
                if '.' in url and ' ' not in url:
                    url = 'https://' + url
                else:
                    # Treat as search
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
        self.url_bar.setText(url.toString())
        
    def on_load_finished(self):
        # Update navigation buttons
        self.back_btn.setEnabled(self.browser.history().canGoBack())
        self.forward_btn.setEnabled(self.browser.history().canGoForward())


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SimpleBrowser")
    
    browser = SimpleBrowser()
    browser.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()