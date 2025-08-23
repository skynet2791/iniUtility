import sys
import os
import json
import re
from PySide6.QtWidgets import QApplication, QMainWindow, QTableWidgetItem
from PySide6.QtGui import QStandardItemModel, QStandardItem
from iniUtility_ui import Ui_MainWindow

INI_PATH = os.path.join(os.path.dirname(__file__), 'ini', 'rulesmo.ini')
TYPE_JSON_PATH = os.path.join(os.path.dirname(__file__), 'cfg', 'type.json')

def parse_ini_with_comments(filepath):
    # 返回 sections, section_items, section_lines
    sections = {}
    section_items = {}
    section_lines = {}
    current_section = None
    with open(filepath, encoding='utf-8') as f:
        lines = f.readlines()
    for idx, line in enumerate(lines):
        lstr = line.strip()
        if lstr.startswith('[') and lstr.endswith(']'):
            current_section = lstr[1:-1].strip()
            sections[current_section] = []
            section_items[current_section] = {}
            section_lines[current_section] = []
        elif current_section:
            section_lines[current_section].append((idx, line))
            if '=' in lstr and not lstr.startswith(';'):
                key, value = lstr.split('=', 1)
                key, value = key.strip(), value.strip()
                sections[current_section].append(key)
                section_items[current_section][key] = value
    return sections, section_items, section_lines, lines

def load_type_json(filepath):
    with open(filepath, encoding='utf-8') as f:
        data = json.load(f)
    return data.get('type', {})

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.type_map = load_type_json(TYPE_JSON_PATH)
        self.sections, self.section_items, self.section_lines, self.ini_lines = parse_ini_with_comments(INI_PATH)
        self.tree_model = QStandardItemModel()
        self.ui.treeView.setModel(self.tree_model)
        self.ui.treeView.setHeaderHidden(True)
        self.build_tree()
        self.ui.treeView.selectionModel().selectionChanged.connect(self.on_tree_selected)
        self.ui.searchButton.clicked.connect(self.on_search)
        self.ui.saveButton.clicked.connect(self.on_save)
        self.current_section = None

    def build_tree(self, search_keyword=None):
        self.tree_model.clear()
        # 统计所有已分类的section
        classified_sections = set()
        for type_name, type_section in self.type_map.items():
            type_item = QStandardItem(type_name)
            if type_section:
                # type_section是一个包含其他section名称的列表
                if type_section in self.sections:
                    for key in self.sections[type_section]:
                        sec_name = self.section_items[type_section][key]
                        if sec_name in self.sections:
                            if search_keyword and search_keyword not in sec_name:
                                continue
                            sec_item = QStandardItem(sec_name)
                            type_item.appendRow(sec_item)
                            classified_sections.add(sec_name)
                    # type_section本身也作为二级
                    if search_keyword and search_keyword not in type_section:
                        pass
                    else:
                        type_item.appendRow(QStandardItem(type_section))
                        classified_sections.add(type_section)
            self.tree_model.appendRow(type_item)
        # “其他”分组
        other_item = QStandardItem("其他")
        for sec in self.sections:
            if sec not in classified_sections and sec != '':
                if search_keyword and search_keyword not in sec:
                    continue
                other_item.appendRow(QStandardItem(sec))
        self.tree_model.appendRow(other_item)

    def on_tree_selected(self, selected, deselected):
        indexes = selected.indexes()
        if not indexes or indexes[0].parent().isValid() is False:
            # 只处理二级分组
            return
        section = indexes[0].data()
        self.current_section = section
        items = self.section_items.get(section, {})
        self.ui.tableWidget.clear()
        self.ui.tableWidget.setRowCount(len(items))
        self.ui.tableWidget.setColumnCount(2)
        self.ui.tableWidget.setHorizontalHeaderLabels(['Key', 'Value'])
        for row, (key, value) in enumerate(items.items()):
            self.ui.tableWidget.setItem(row, 0, QTableWidgetItem(key))
            self.ui.tableWidget.setItem(row, 1, QTableWidgetItem(value))

    def on_search(self):
        keyword = self.ui.lineEdit.text().strip()
        self.build_tree(search_keyword=keyword if keyword else None)

    def on_save(self):
        if not self.current_section:
            return
        # 读取table内容，更新section_items
        items = {}
        for row in range(self.ui.tableWidget.rowCount()):
            key_item = self.ui.tableWidget.item(row, 0)
            val_item = self.ui.tableWidget.item(row, 1)
            if key_item and val_item:
                items[key_item.text()] = val_item.text()
        self.section_items[self.current_section] = items
        # 更新ini_lines内容，只修改键值对，保留注释和其他内容
        lines = self.ini_lines.copy()
        sec_lines = self.section_lines[self.current_section]
        for idx, line in sec_lines:
            lstr = line.strip()
            if '=' in lstr and not lstr.startswith(';'):
                key = lstr.split('=', 1)[0].strip()
                if key in items:
                    new_line = f"{key}={items[key]}\n"
                    lines[idx] = new_line
        with open(INI_PATH, 'w', encoding='utf-8') as f:
            f.writelines(lines)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())