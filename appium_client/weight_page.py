from __future__ import annotations

import os
import re
import subprocess
import time
from collections.abc import Iterable
from pathlib import Path

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class WeightPage:
    def __init__(self, driver: WebDriver, timeout: float = 20.0) -> None:
        self.driver = driver
        self.wait = WebDriverWait(driver, timeout)

    def launch_app(self, api_base_url: str | None = None) -> None:
        self._adb_shell(["am", "force-stop", "app.tinks.tink"])
        if api_base_url:
            self._adb_shell(
                [
                    "am",
                    "broadcast",
                    "-n",
                    "app.tinks.tink/.debug.ApiBaseUrlOverrideReceiver",
                    "-a",
                    "app.tinks.tink.debug.SET_API_BASE_URL",
                    "--es",
                    "base_url",
                    api_base_url,
                ]
            )
        self._adb_shell(
            [
                "am",
                "start",
                "-W",
                "-n",
                "app.tinks.tink/.MainActivity",
                "-a",
                "android.intent.action.MAIN",
                "-c",
                "android.intent.category.LAUNCHER",
            ]
        )

    def open_weight_from_drawer(self) -> None:
        self.launch_app(os.environ.get("TINK_ANDROID_API_BASE_URL_OVERRIDE"))
        menu_button_locators = [
            (AppiumBy.ID, "app.tinks.tink:id/top_bar_menu_button"),
            (AppiumBy.ID, "top_bar_menu_button"),
            (AppiumBy.ACCESSIBILITY_ID, "打开抽屉"),
        ]
        self.return_to_top_level_if_needed(menu_button_locators)
        self.tap_first(menu_button_locators)
        self.tap_first(
            [
                (AppiumBy.ID, "app.tinks.tink:id/drawer_destination_weight"),
                (AppiumBy.ID, "drawer_destination_weight"),
                (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("健康")'),
                (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("体重")'),
            ]
        )
        weight_tab_elements = self._find_by_test_tag_now("health_nav_weight")
        if weight_tab_elements:
            weight_tab_elements[0].click()
        else:
            try:
                self.tap_first(
                    [
                        (AppiumBy.ID, "app.tinks.tink:id/health_nav_weight"),
                        (AppiumBy.ID, "health_nav_weight"),
                        (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("体重")'),
                    ],
                    timeout=3,
                )
            except Exception:
                pass
        self.wait_for_text("体重趋势")

    def tap_drawer_destination(self, tag: str) -> None:
        self.find_by_test_tag("drawer_destination_home")
        viewport = self.driver.get_window_size()
        for _ in range(5):
            visible = next((item for item in self._find_by_test_tag_now(tag) if item.is_displayed()), None)
            if visible is not None:
                visible.click()
                return

            self.driver.execute_script("mobile: scrollGesture", {
                "left": 12,
                "top": 40,
                "width": int(viewport["width"] * 0.6),
                "height": viewport["height"] - 100,
                "direction": "down",
                "percent": 0.9,
            })
        self.find_by_test_tag(tag).click()

    def assert_current_weight_blank(self) -> None:
        self._bring_weight_control_into_view()
        self.wait_for_text("体重趋势")
        values = self._decimal_text_values()
        assert not values, f"Expected current weight value to be blank, found {values}"

    def assert_current_weight_is(self, weight: float) -> None:
        self._bring_weight_control_into_view()
        expected_text = f"{weight:.1f}"
        self.wait.until(
            lambda _: self._has_exact_text(expected_text)
            or self._has_exact_content_description(f"current weight {expected_text}")
            or self._current_weight_is_close_to(weight)
        )

    def assert_status_shows_last_date(self, date_text: str) -> None:
        self.wait_for_text(f"上次记录: {date_text}")

    def assert_status_shows_today_recorded(self) -> None:
        self.wait_for_text("今日已记录")

    def open_history(self) -> None:
        history_button_locators = [
            (AppiumBy.ID, "app.tinks.tink:id/weight_history_button"),
            (AppiumBy.ID, "weight_history_button"),
            (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().resourceId("weight_history_button")'),
            (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("查看所有历史记录")'),
        ]
        self.scroll_weight_dashboard_to(history_button_locators)
        self.tap_first(history_button_locators)
        self.wait_for_any_text(["体重历史", "暂无体重记录", "斤"])

    def go_back(self) -> None:
        try:
            self.tap_accessibility("返回上级")
        except TimeoutException:
            self.driver.back()

    def adjust_weight_to(self, target_weight: float) -> None:
        drag_area = self.find_by_test_tag("weight_drag_area")
        rect = drag_area.rect
        x = rect["x"] + rect["width"] // 2
        center_y = rect["y"] + rect["height"] // 2
        min_y = rect["y"] + int(rect["height"] * 0.15)
        max_y = rect["y"] + int(rect["height"] * 0.85)

        for _ in range(20):
            current = self.current_weight_value()
            diff = target_weight - current
            if abs(diff) <= 0.05:
                return

            drag_pixels = max(-120, min(120, int(-diff * 300)))
            if drag_pixels == 0:
                drag_pixels = -1 if diff > 0 else 1
            end_y = max(min_y, min(max_y, center_y + drag_pixels))
            self.driver.swipe(x, center_y, x, end_y, 450)
            self.wait.until(lambda _: abs(self.current_weight_value() - current) >= 0.05)

        raise AssertionError(
            f"Unable to adjust current weight from {self.current_weight_value():.1f} "
            f"to {target_weight:.1f}"
        )

    def add_current_weight(self) -> float:
        button = self.find_first_present(
            [
                (AppiumBy.ID, "app.tinks.tink:id/weight_add_record_button"),
                (AppiumBy.ID, "weight_add_record_button"),
                (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().resourceId("weight_add_record_button")'),
                (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textContains("添加新记录")'),
                (AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().textContains("记录")'),
            ]
        )
        added_weight = self._parse_first_float(button.text) if button.text else self.current_weight_value()
        button.click()
        return added_weight

    def add_weight_by_drag(self) -> float:
        drag_area = self.find_by_test_tag("weight_drag_area")
        rect = drag_area.rect
        start_x = rect["x"] + rect["width"] // 2
        start_y = rect["y"] + int(rect["height"] * 0.75)
        end_y = rect["y"] + int(rect["height"] * 0.2)
        self.driver.swipe(start_x, start_y, start_x, end_y, 700)
        return self.add_current_weight()

    def current_weight_value(self) -> float:
        self._bring_weight_control_into_view()
        elements = self._find_by_test_tag_now("weight_current_value")
        if not elements:
            elements = self.driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                r'new UiSelector().descriptionMatches("current weight \\d+\\.\\d")',
            )
        if not elements:
            values = self._decimal_text_values()
            if values:
                return values[0]

        for element in elements:
            try:
                return float(element.text)
            except ValueError:
                continue

        raise AssertionError("Unable to read current weight value from the Android UI")

    def _current_weight_is_close_to(self, weight: float) -> bool:
        try:
            return abs(self.current_weight_value() - weight) <= 0.05
        except AssertionError:
            return False

    def assert_history_contains_weight(self, weight: float) -> None:
        self.wait_for_text(f"{weight:.1f} 斤")

    def assert_history_empty(self) -> None:
        self.wait_for_text("暂无体重记录")

    def assert_history_does_not_contain_weight(self, weight: float) -> None:
        text = f"{weight:.1f} 斤"
        self.wait.until(
            lambda _: not self.driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f'new UiSelector().text("{text}")',
            )
        )

    def assert_history_does_not_contain_weight_id(self, weight_id: int) -> None:
        tags = [
            f"app.tinks.tink:id/weight_history_item_{weight_id}",
            f"weight_history_item_{weight_id}",
            f"app.tinks.tink:id/weight_delete_button_{weight_id}",
            f"weight_delete_button_{weight_id}",
        ]
        self.wait.until(
            lambda _: not any(self.driver.find_elements(AppiumBy.ID, tag) for tag in tags)
        )

    def assert_api_failure_visible(self) -> None:
        self.wait_for_text("Request failed")

    def assert_trend_empty(self) -> None:
        self._scroll_until_text("暂无趋势数据")
        self.wait_for_text("暂无趋势数据")

    def assert_trend_has_data(self) -> None:
        self._bring_trend_chart_into_view()
        self.wait.until(
            lambda _: not self.driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                'new UiSelector().text("暂无趋势数据")',
            )
        )

    def select_month_trend(self) -> None:
        self._bring_trend_toggle_into_view("weight_trend_month")
        self.tap_first(
            [
                (AppiumBy.ID, "app.tinks.tink:id/weight_trend_month"),
                (AppiumBy.ID, "weight_trend_month"),
                (AppiumBy.ACCESSIBILITY_ID, "本月"),
            ]
        )

    def select_all_trend(self) -> None:
        self._bring_trend_toggle_into_view("weight_trend_all")
        self.tap_first(
            [
                (AppiumBy.ID, "app.tinks.tink:id/weight_trend_all"),
                (AppiumBy.ID, "weight_trend_all"),
                (AppiumBy.ACCESSIBILITY_ID, "全部"),
            ]
        )

    def scroll_to_test_tag(self, tag: str) -> None:
        locators = [
            (AppiumBy.ID, f"app.tinks.tink:id/{tag}"),
            (AppiumBy.ID, tag),
            (AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().resourceId("{tag}")'),
        ]
        self.scroll_weight_dashboard_to(locators)

    def delete_weight(self, weight_id: int) -> None:
        tag = f"weight_delete_button_{weight_id}"
        locators = [
            (AppiumBy.ID, f"app.tinks.tink:id/{tag}"),
            (AppiumBy.ID, tag),
            (AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().resourceId("{tag}")'),
        ]
        if not self._find_first_present(locators):
            history = self.find_by_test_tag("weight_history_list")
            # A newly fetched row can be inserted just above the anchored first visible item.
            self.driver.execute_script("mobile: scrollGesture", {
                "elementId": history.id,
                "direction": "up",
                "percent": 0.9,
            })
        self.tap_first(locators)

    def wait_for_text(self, text: str) -> WebElement:
        try:
            return self.wait.until(
                EC.presence_of_element_located(
                    (AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().text("{text}")')
                )
            )
        except TimeoutException:
            self._capture_diagnostics(f"text-missing-{self._safe_name(text)}")
            raise

    def wait_for_any_text(self, texts: Iterable[str]) -> WebElement:
        def find_any(_: WebDriver) -> WebElement | bool:
            for text in texts:
                try:
                    return self.driver.find_element(
                        AppiumBy.ANDROID_UIAUTOMATOR,
                        f'new UiSelector().textContains("{text}")',
                    )
                except NoSuchElementException:
                    continue
            return False

        return self.wait.until(find_any)

    def wait_until_weight_changes(self, previous: float) -> None:
        self.wait.until(lambda _: abs(self.current_weight_value() - previous) >= 0.05)

    def find_by_test_tag(self, tag: str) -> WebElement:
        return self.find_first_present(
            [
                (AppiumBy.ID, f"app.tinks.tink:id/{tag}"),
                (AppiumBy.ID, tag),
                (AppiumBy.ANDROID_UIAUTOMATOR, f'new UiSelector().resourceId("{tag}")'),
            ]
        )

    def _find_by_test_tag_now(self, tag: str) -> list[WebElement]:
        elements = self.driver.find_elements(AppiumBy.ID, f"app.tinks.tink:id/{tag}")
        if elements:
            return elements
        elements = self.driver.find_elements(AppiumBy.ID, tag)
        if elements:
            return elements
        return self.driver.find_elements(
            AppiumBy.ANDROID_UIAUTOMATOR,
            f'new UiSelector().resourceId("{tag}")',
        )


    def _decimal_text_values(self) -> list[float]:
        values: list[float] = []
        for text in re.findall(r'content-desc="current weight (\d+(?:\.\d+)?)"', self.driver.page_source):
            try:
                values.append(float(text))
            except ValueError:
                continue
        for text in re.findall(r'text="(\d+(?:\.\d+)?)"', self.driver.page_source):
            try:
                values.append(float(text))
            except ValueError:
                continue
        return values

    def _has_exact_text(self, text: str) -> bool:
        escaped = re.escape(text)
        return re.search(rf'text="{escaped}"', self.driver.page_source) is not None

    def _has_exact_content_description(self, text: str) -> bool:
        escaped = re.escape(text)
        return re.search(rf'content-desc="{escaped}"', self.driver.page_source) is not None

    def find_first_present(self, locators: Iterable[tuple[str, str]]) -> WebElement:
        return self.wait.until(lambda _: self._find_first_present(locators))

    def tap_accessibility(self, label: str) -> None:
        self.wait.until(EC.element_to_be_clickable((AppiumBy.ACCESSIBILITY_ID, label))).click()

    def return_to_top_level_if_needed(self, menu_button_locators: Iterable[tuple[str, str]]) -> None:
        locator_list = list(menu_button_locators)
        back_button_locators = [
            (AppiumBy.ID, "app.tinks.tink:id/top_bar_back_button"),
            (AppiumBy.ID, "top_bar_back_button"),
            (AppiumBy.ACCESSIBILITY_ID, "返回上级"),
        ]

        for _ in range(3):
            if self._find_first_present(locator_list):
                return

            back_button = self._find_first_present(back_button_locators)
            if back_button:
                back_button.click()
            else:
                self.driver.back()
            time.sleep(0.5)

    def scroll_weight_dashboard_to(self, locators: Iterable[tuple[str, str]]) -> None:
        locator_list = list(locators)
        if self._find_first_present(locator_list):
            return

        for _ in range(4):
            if self._scroll_weight_dashboard_once():
                time.sleep(0.5)
            else:
                self._swipe_page_up()
            if self._find_first_present(locator_list):
                return

        self._capture_diagnostics("scroll-target-missing")

    def tap_first(self, locators: Iterable[tuple[str, str]]) -> None:
        locator_list = list(locators)
        element = self._find_first_present(locator_list)
        if element:
            element.click()
            return

        last_error: Exception | None = None
        for locator in locator_list:
            try:
                WebDriverWait(self.driver, 3).until(EC.element_to_be_clickable(locator)).click()
                return
            except (NoSuchElementException, TimeoutException) as exc:
                last_error = exc
        self._capture_diagnostics("tap-first-failed")
        raise AssertionError(f"Unable to tap any locator: {locator_list}") from last_error

    def _find_first_present(self, locators: Iterable[tuple[str, str]]) -> WebElement | bool:
        for locator in locators:
            try:
                return self.driver.find_element(*locator)
            except NoSuchElementException:
                continue
        return False

    def _scroll_weight_dashboard_once(self) -> bool:
        try:
            dashboard = self.find_by_test_tag("weight_dashboard_list")
            rect = dashboard.rect
            return bool(
                self.driver.execute_script(
                    "mobile: scrollGesture",
                    {
                        "left": rect["x"],
                        "top": rect["y"],
                        "width": rect["width"],
                        "height": rect["height"],
                        "direction": "up",
                        "percent": 0.8,
                    },
                )
            )
        except Exception:
            return False

    def _swipe_page_up(self) -> None:
        rect = self.driver.get_window_rect()
        x = rect["x"] + rect["width"] // 2
        start_y = rect["y"] + int(rect["height"] * 0.82)
        end_y = rect["y"] + int(rect["height"] * 0.28)
        self.driver.swipe(x, start_y, x, end_y, 500)

    def _swipe_page_down(self) -> None:
        rect = self.driver.get_window_rect()
        x = rect["x"] + rect["width"] // 2
        start_y = rect["y"] + int(rect["height"] * 0.28)
        end_y = rect["y"] + int(rect["height"] * 0.82)
        self.driver.swipe(x, start_y, x, end_y, 500)

    def _bring_trend_toggle_into_view(self, tag: str) -> None:
        if self._find_by_test_tag_now(tag):
            return

        for _ in range(3):
            self._swipe_page_down()
            time.sleep(0.3)
            if self._find_by_test_tag_now(tag):
                return

        for _ in range(3):
            self._swipe_page_up()
            time.sleep(0.3)
            if self._find_by_test_tag_now(tag):
                return

    def _bring_trend_chart_into_view(self) -> None:
        if self._find_by_test_tag_now("weight_trend_chart"):
            return

        for _ in range(5):
            if self._find_by_test_tag_now("weight_trend_chart"):
                return
            self._swipe_page_up()
            time.sleep(0.4)

    def _scroll_until_text(self, text: str) -> None:
        if text in self.driver.page_source:
            return

        for _ in range(6):
            self._swipe_page_up()
            time.sleep(0.4)
            if text in self.driver.page_source:
                return

    def _bring_weight_control_into_view(self) -> None:
        if self._find_by_test_tag_now("weight_current_value") or "还没有体重记录" in self.driver.page_source:
            return

        for _ in range(6):
            self._swipe_page_down()
            time.sleep(0.3)
            if (
                self._find_by_test_tag_now("weight_current_value")
                or "还没有体重记录" in self.driver.page_source
            ):
                return

    def _parse_first_float(self, text: str) -> float:
        match = re.search(r"\d+(?:\.\d+)?", text)
        if not match:
            raise AssertionError(f"Unable to parse weight from text: {text}")
        return float(match.group())

    def _capture_diagnostics(self, name: str) -> None:
        report_dir = os.environ.get("TINK_ANDROID_REPORT_DIR")
        if not report_dir:
            return

        output_dir = Path(report_dir) / "diagnostics"
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = f"{int(time.time() * 1000)}-{name}"

        try:
            (output_dir / f"{stamp}.xml").write_text(self.driver.page_source, encoding="utf-8")
        except Exception:
            pass

        try:
            self.driver.save_screenshot(str(output_dir / f"{stamp}.png"))
        except Exception:
            pass

    def _safe_name(self, text: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", text).strip("-")
        return safe[:60] or "text"

    def _adb_shell(self, args: list[str]) -> None:
        command = ["adb"]
        if os.environ.get("ANDROID_SERIAL"):
            command.extend(["-s", os.environ["ANDROID_SERIAL"]])
        command.extend(["shell", *args])
        subprocess.run(command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
