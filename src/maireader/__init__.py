import sys
import os
import re

import pylibjxl
from PIL import Image

from PyQt6.QtWidgets import (QScrollArea, QMainWindow, QApplication, QWidget,
QVBoxLayout, QLabel, QHBoxLayout, QPushButton, QSlider)
from PyQt6.QtCore import Qt, QEvent, QSignalBlocker, QTimer
from PyQt6.QtGui import QImage, QPixmap, QPainter

class NonScrollingScrollArea(QScrollArea):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def wheelEvent(self, event):
        event.ignore() 

class MangaViewer(QMainWindow):
    def __init__(self, image_dir):
        super().__init__()
        self.setWindowTitle(f"maireader - {image_dir}")
        self.resize(1200, 800)

        self.is_zoomed = False
        self.is_spread = True
        self.has_cover = True
        self.last_mouse_pos = None
        self.zoom_center_pos = None

        self.image_dir = image_dir
        self.pages = self.load_image_paths()
        self.spreads = self.group_into_spreads()
        self.current_spread_idx = 0

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)

        # Mouse scrolling is disabled in the image scroll area, because:
        # 1) Mouse scroll functionality is used for changing the pages, and it
        #    is useful in 100% zoom mode as well because the user may be reading
        #    low resolution manga and using the mode to avoid blurry upscaling
        # 2) When zoomed in the user is likely to want to also scroll
        #    horizontally, so they'll have to drag with the mouse anyways
        self.scroll_area = NonScrollingScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.display_widget = QLabel()
        self.display_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.display_widget.setContentsMargins(0, 0, 0, 0)

        self.scroll_area.setWidget(self.display_widget)
        self.main_layout.addWidget(self.scroll_area)

        # Single controls bar to save space
        self.controls_layout = QHBoxLayout()
        self.controls_layout.setContentsMargins(5, 0, 5, 5)

        self.zoom_btn = QPushButton("Zoom: Fit")
        self.zoom_btn.clicked.connect(self.toggle_zoom)
        # The text will change - avoid the widgets moving around by setting a
        # fixed width
        self.zoom_btn.setFixedWidth(90) 
        self.controls_layout.addWidget(self.zoom_btn)

        self.view_btn = QPushButton("View: Spread")
        self.view_btn.clicked.connect(self.toggle_view)
        self.view_btn.setFixedWidth(90) 
        self.controls_layout.addWidget(self.view_btn)

        self.cover_btn = QPushButton("Cover: Yes")
        self.cover_btn.clicked.connect(self.toggle_cover)
        self.cover_btn.setFixedWidth(90) 
        self.controls_layout.addWidget(self.cover_btn)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setInvertedAppearance(True) 
        self.slider.setInvertedControls(True)   
        self.slider.setMinimum(0)
        if self.spreads:
            self.slider.setMaximum(len(self.spreads) - 1)
        self.slider.valueChanged.connect(self.slider_changed)
        self.controls_layout.addWidget(self.slider)

        self.page_label = QLabel("")
        self.page_label.setFixedWidth(100) 
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        self.controls_layout.addWidget(self.page_label)

        self.main_layout.addLayout(self.controls_layout)

        # An event filter is used as otherwise arrow keys are not detected
        QApplication.instance().installEventFilter(self)

        if self.spreads:
            self.show() 
            self.show_spread()

    def load_image_paths(self):
        try:
            files = os.listdir(self.image_dir)
        except:
            print(f"Error: Could not list directory {self.image_dir}")
            return []
        files = [f for f in files if f.lower().endswith(tuple(Image.registered_extensions().keys()))]
        # Sort filenames numerically
        files.sort(key=lambda x: int(re.search(r'\d+', x).group()) if re.search(r'\d+', x) else 0)
        return [os.path.join(self.image_dir, f) for f in files]

    def group_into_spreads(self):
        if not self.pages:
            return []

        spreads = []
        if self.has_cover:
            spreads = [[self.pages[0]]]
        for i in range(len(spreads), len(self.pages), 2):
            pair = [self.pages[i]]
            if i + 1 < len(self.pages):
                # For manga (right-to-left reading), the second page comes first
                # in a spread
                pair = [self.pages[i+1], self.pages[i]] 
            spreads.append(pair)
        return spreads

    def open_pixmap(self, fn):
        # Use PIL to load the images as PyQt does not support JXL or WebP
        # Convert to a Qt image immediately as Qt image operations are faster
        try:
            pil_img = Image.open(fn)
            # If the image is corrupt, pylibjxl may not fail in open(), but may
            # fail in convert()
            if pil_img.mode != "RGBA":
                pil_img = pil_img.convert("RGBA")
        except:
            print(f"Error: Could not load image {fn}")
            # Substitute fake 1px image for now
            pil_img = Image.new(size=(1, 1), mode="RGBA")
        data = pil_img.tobytes("raw", "RGBA")
        qimg = QImage(data, pil_img.width, pil_img.height, QImage.Format.Format_RGBA8888)
        return QPixmap.fromImage(qimg)

    def show_spread(self):
        if not self.spreads:
            return

        with QSignalBlocker(self.slider):
            self.slider.setValue(self.current_spread_idx)

        current_pages_str = ", ".join(f"{self.pages.index(p)}" for p in self.spreads[self.current_spread_idx])
        self.page_label.setText(f"{current_pages_str} / {len(self.pages) - 1}")

        self.current_pixmaps = [self.open_pixmap(p) for p in self.spreads[self.current_spread_idx]]
        self.update_display()

    def toggle_view(self):
        self.is_spread = not self.is_spread
        if self.is_spread:
            self.view_btn.setText("View: Spread")
            self.spreads = self.group_into_spreads()
            # Since the maximum is reduced, Qt will clamp the slider value,
            # which will trigger an undesired page change and render
            # Since the correct page will be set right after anyways, avoid
            # this trigger with QSignalBlocker
            with QSignalBlocker(self.slider):
                self.slider.setMaximum(len(self.spreads) - 1)

            # Adding 1 here fixes going back a page if toggled while on an
            # unpaired last page
            self.current_spread_idx = min(len(self.spreads) - 1, (self.current_spread_idx + 1) // 2)
            self.show_spread()

            # If was on zoom 100%, now the image may not fit, and scrollbars
            # will appear - don't forget to center them
            QTimer.singleShot(0, self.center_scrollbars)
        else:
            self.view_btn.setText("View: Single")
            self.spreads = [[p] for p in self.pages]
            self.slider.setMaximum(len(self.spreads) - 1)
            self.current_spread_idx = min(len(self.spreads) - 1, self.current_spread_idx * 2)
            self.show_spread()

    def toggle_cover(self):
        self.has_cover = not self.has_cover
        if self.has_cover:
            self.cover_btn.setText("Cover: Yes")
            if self.is_spread:
                self.spreads = self.group_into_spreads()
                self.slider.setMaximum(len(self.spreads) - 1)
                self.show_spread()

                # If was on zoom 100%, now the image may not fit, and scrollbars
                # will appear - don't forget to center them
                QTimer.singleShot(0, self.center_scrollbars)
        else:
            self.cover_btn.setText("Cover: No")
            if self.is_spread:
                self.spreads = self.group_into_spreads()
                # If the maximum is reduced, Qt will clamp the slider value,
                # which will trigger an undesired page change and render
                # It is necessary to always rerender, so avoid this trigger with
                # QSignalBlocker and clamp and rerender manually
                with QSignalBlocker(self.slider):
                    self.slider.setMaximum(len(self.spreads) - 1)
                self.current_spread_idx = min(len(self.spreads) - 1, self.current_spread_idx)
                self.show_spread()

                # If was on zoom 100%, now the image may not fit, and scrollbars
                # will appear - don't forget to center them
                QTimer.singleShot(0, self.center_scrollbars)

    def toggle_zoom(self):
        self.is_zoomed = not self.is_zoomed
        if self.is_zoomed:
            self.zoom_btn.setText("Zoom: 100%")
            self.scroll_area.setWidgetResizable(False)
            QTimer.singleShot(0, self.center_scrollbars)
        else:
            self.zoom_btn.setText("Zoom: Fit")
            self.scroll_area.setWidgetResizable(True)
            self.zoom_center_pos = None
        self.update_display()

    def update_display(self):
        if not hasattr(self, "current_pixmaps"):
            return

        combined_w = sum(img.width() for img in self.current_pixmaps)
        combined_h = max(img.height() for img in self.current_pixmaps)

        scale = 1.0
        if not self.is_zoomed:
            view_rect = self.scroll_area.contentsRect()
            scale = min(view_rect.width() / combined_w, view_rect.height() / combined_h)
            combined_w = int(combined_w * scale)
            combined_h = int(combined_h * scale)

        combined_pixmap = QPixmap(combined_w, combined_h)
        combined_pixmap.fill(Qt.GlobalColor.transparent)
        current_x = 0
        painter = QPainter(combined_pixmap)
        for px in self.current_pixmaps:
            if not self.is_zoomed:
                w = int(px.width() * scale)
                h = int(px.height() * scale)
                # Slower but looks better than scaling using QPainter
                px = px.scaled(w, h, transformMode=Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(current_x, (combined_h - px.height()) // 2, px)
            current_x += px.width()
        painter.end()

        self.display_widget.setPixmap(combined_pixmap)
        if self.is_zoomed:
            self.display_widget.setFixedSize(combined_pixmap.size())
        else:
            # Hides the scrollbars
            self.display_widget.setMinimumSize(1, 1)
            # Fixes the image being cut-off when navigating to a larger page
            self.display_widget.setMaximumSize(16777215, 16777215)

    def center_scrollbars(self):
        hbar = self.scroll_area.horizontalScrollBar()
        vbar = self.scroll_area.verticalScrollBar()

        if self.zoom_center_pos == None:
            hbar.setValue((hbar.maximum() + hbar.minimum()) // 2)
            vbar.setValue((vbar.maximum() + vbar.minimum()) // 2)
        else:
            img_w = self.display_widget.pixmap().rect().width()
            img_h = self.display_widget.pixmap().rect().height()

            viewport_w = self.scroll_area.viewport().width()
            viewport_h = self.scroll_area.viewport().height()
            
            target_x = self.zoom_center_pos[0] * img_w
            target_y = self.zoom_center_pos[1] * img_h

            hbar.setValue(int(target_x - (viewport_w / 2)))
            vbar.setValue(int(target_y - (viewport_h / 2)))

    def resizeEvent(self, event):
        if not self.is_zoomed:
            self.update_display()

    def slider_changed(self, value):
        if 0 <= value < len(self.spreads):
            self.current_spread_idx = value
            self.show_spread()

    def wheelEvent(self, event):
        # Use the wheel to turn pages
        delta = event.angleDelta().y()
        if delta < 0: # Scroll Down -> Next Page
            if self.current_spread_idx < len(self.spreads) - 1:
                self.slider.setValue(self.current_spread_idx + 1)
        elif delta > 0: # Scroll Up -> Previous Page
            if self.current_spread_idx > 0:
                self.slider.setValue(self.current_spread_idx - 1)

    def eventFilter(self, source, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Down):
                if self.current_spread_idx < len(self.spreads) - 1:
                    self.slider.setValue(self.current_spread_idx + 1)
                return True
            elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Up):
                if self.current_spread_idx > 0:
                    self.slider.setValue(self.current_spread_idx - 1)
                return True

        # Toggle zoom on right click
        # Use the mouse coordinates to determine whether the view was clicked
        # as the source method stops working when clicking rapidly
        if event.type() == QEvent.Type.MouseButtonPress:
            if self.scroll_area.viewport().rect().contains(self.mapFromGlobal(event.globalPosition().toPoint())):
                if event.button() == Qt.MouseButton.RightButton:
                    # Center the zoom where the mouse was clicked
                    if not self.is_zoomed:
                        pos = self.display_widget.mapFromGlobal(event.globalPosition().toPoint())
                        pixmap = self.display_widget.pixmap()

                        # Calculate the offset from the center of the image to
                        # the edge of the label
                        offset_x = (self.display_widget.width() - pixmap.width()) / 2
                        offset_y = (self.display_widget.height() - pixmap.height()) / 2

                        # Store the position in normalized image coordinates
                        # Clamping is not necessary, Qt will handle that
                        self.zoom_center_pos = (
                            (pos.x() - offset_x) / pixmap.width(),
                            (pos.y() - offset_y) / pixmap.height()
                        )

                    self.toggle_zoom()
                    return True

        # Pan zoomed image on mouse drag
        # Do not use the mouse coordinates method here as that would stop the
        # drag if the mouse moved beyond the widget
        if source is self.display_widget and self.is_zoomed:
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    self.last_mouse_pos = event.globalPosition().toPoint()
                    return True

            elif event.type() == QEvent.Type.MouseMove and self.last_mouse_pos is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    delta = event.globalPosition().toPoint() - self.last_mouse_pos
                    hbar = self.scroll_area.horizontalScrollBar()
                    vbar = self.scroll_area.verticalScrollBar()
                    hbar.setValue(hbar.value() - delta.x())
                    vbar.setValue(vbar.value() - delta.y())
                    self.last_mouse_pos = event.globalPosition().toPoint()
                    return True

            elif event.type() == QEvent.Type.MouseButtonRelease:
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.last_mouse_pos = None
                return True

        return super().eventFilter(source, event)

def main():
    pylibjxl.register_pillow()

    path = "."
    if len(sys.argv) == 2:
        path = sys.argv[1]
    elif len(sys.argv) > 2:
        print("Usage: maireader [path]")
        sys.exit(1)

    app = QApplication(sys.argv)
    viewer = MangaViewer(path)
    viewer.show()
    sys.exit(app.exec())
