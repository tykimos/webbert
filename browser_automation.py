#!/usr/bin/env python3

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
import time
import sys

class BrowserAutomation:
    def __init__(self, headless=False):
        self.driver = None
        self.headless = headless
        self.setup_driver()
    
    def setup_driver(self):
        chrome_options = webdriver.ChromeOptions()
        
        if self.headless:
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--disable-gpu')
        
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--window-size=1920,1080')
        
        try:
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            print("✓ Browser initialized successfully")
        except Exception as e:
            print(f"✗ Failed to initialize browser: {e}")
            sys.exit(1)
    
    def navigate_to(self, url):
        try:
            self.driver.get(url)
            print(f"✓ Navigated to: {url}")
            return True
        except Exception as e:
            print(f"✗ Failed to navigate: {e}")
            return False
    
    def find_element(self, by, value, timeout=10):
        try:
            element = WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((by, value))
            )
            return element
        except TimeoutException:
            print(f"✗ Element not found: {value}")
            return None
    
    def click_element(self, by, value):
        element = self.find_element(by, value)
        if element:
            try:
                element.click()
                print(f"✓ Clicked element: {value}")
                return True
            except Exception as e:
                print(f"✗ Failed to click: {e}")
        return False
    
    def enter_text(self, by, value, text):
        element = self.find_element(by, value)
        if element:
            try:
                element.clear()
                element.send_keys(text)
                print(f"✓ Entered text in: {value}")
                return True
            except Exception as e:
                print(f"✗ Failed to enter text: {e}")
        return False
    
    def get_text(self, by, value):
        element = self.find_element(by, value)
        if element:
            return element.text
        return None
    
    def wait(self, seconds):
        time.sleep(seconds)
    
    def take_screenshot(self, filename="screenshot.png"):
        try:
            self.driver.save_screenshot(filename)
            print(f"✓ Screenshot saved: {filename}")
            return True
        except Exception as e:
            print(f"✗ Failed to take screenshot: {e}")
            return False
    
    def execute_script(self, script):
        try:
            result = self.driver.execute_script(script)
            print("✓ Script executed successfully")
            return result
        except Exception as e:
            print(f"✗ Script execution failed: {e}")
            return None
    
    def get_current_url(self):
        return self.driver.current_url
    
    def get_page_title(self):
        return self.driver.title
    
    def close(self):
        if self.driver:
            self.driver.quit()
            print("✓ Browser closed")

def main():
    browser = BrowserAutomation(headless=False)
    
    try:
        browser.navigate_to("https://www.google.com")
        
        browser.enter_text(By.NAME, "q", "Python Selenium automation")
        
        browser.click_element(By.NAME, "btnK")
        
        browser.wait(2)
        
        browser.take_screenshot("google_search_results.png")
        
        print(f"Current URL: {browser.get_current_url()}")
        print(f"Page Title: {browser.get_page_title()}")
        
    except Exception as e:
        print(f"Error during automation: {e}")
    
    finally:
        browser.wait(3)
        browser.close()

if __name__ == "__main__":
    main()