import sys
import os
import json
import re
from collections import defaultdict
from PySide6.QtWidgets import QApplication, QMainWindow, QTableWidgetItem
from PySide6.QtGui import QStandardItemModel, QStandardItem
from iniUtility_ui import Ui_MainWindow

INI_PATH = os.path.join(os.path.dirname(__file__), 'ini', 'rulesmo.ini')
CFG_PATH = os.path.join(os.path.dirname(__file__), 'cfg')

def parse_ini_with_comments(filepath, loaded_files=None):
    # 递归解析ini文件，处理[#include]标签
    if loaded_files is None:
        loaded_files = set()
    filepath = os.path.abspath(filepath)
    if filepath in loaded_files or not os.path.exists(filepath):
        return {}, {}, {}, []
    loaded_files.add(filepath)
    sections = {}
    section_items = {}
    section_lines = {}
    includes = []
    current_section = None
    with open(filepath, encoding='utf-8') as f:
        lines = f.readlines()
        for idx, line in enumerate(lines):
            lstr = line.strip()
            in_include_block = False
            if lstr.startswith('[#include]'):
                # 进入[#include]块，收集有效包含文件
                in_include_block = True
                continue
            if lstr.startswith(';[$Include]'):
                in_include_block = True
                continue
            if in_include_block:
                if lstr.startswith(';') or not lstr or '=' not in lstr:
                    continue
                num, inc_file = lstr.split('=', 1)
                inc_file = inc_file.strip()
                if inc_file and inc_file.lower().endswith('.ini'):
                    inc_path = os.path.join(os.path.dirname(filepath), inc_file)
                    if os.path.exists(inc_path):
                        includes.append(inc_path)
                continue
            if lstr.startswith('[') and lstr.endswith(']'):
                in_include_block = False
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
    print('#####################')
    print(includes)
    print(loaded_files)
    # 递归处理包含文件
    for inc_path in includes:
        print('@@@@@@@@@@@@@@@@@')
        print(inc_path)
        inc_sections, inc_items, inc_lines, inc_raw_lines = parse_ini_with_comments(inc_path, loaded_files)
        for sec, keys in inc_sections.items():
            if sec.endswith('Types'):
                # 合并Types后缀的Section
                if sec in sections:
                    # 合并键值对
                    section_items[sec].update(inc_items[sec])
                    sections[sec] = list({*sections[sec], *inc_sections[sec]})
                    section_lines[sec].extend(inc_lines[sec])
                else:
                    sections[sec] = inc_sections[sec]
                    section_items[sec] = inc_items[sec]
                    section_lines[sec] = inc_lines[sec]
            else:
                # 普通Section，包含文件覆盖主文件
                sections[sec] = inc_sections[sec]
                section_items[sec] = inc_items[sec]
                section_lines[sec] = inc_lines[sec]
    return sections, section_items, section_lines, lines

def load_type_json(filepath):
    with open(filepath, encoding='utf-8') as f:
        data = json.load(f)
    return data.get('type', {})

def load_comment_jsons(cfg_path):
    # 按优先级读取所有json文件，合并name字段
    comment_map = {}
    files = []
    for fname in os.listdir(cfg_path):
        if fname.lower() == 'ra2md.json':
            files.append((1000, fname))  # 低优先级
        elif fname.lower().startswith('stringtable') and fname.lower().endswith('.json'):
            try:
                prio = int(re.findall(r'\d+', fname)[0])
            except:
                prio = 0
            files.append((prio, fname))
    files.sort(reverse=True)  # 优先级高的在前
    for _, fname in files:
        fpath = os.path.join(cfg_path, fname)
        try:
            with open(fpath, encoding='utf-8') as f:
                data = json.load(f)
            for k, v in data.items():
                if isinstance(v, str) and k.lower().startswith('name:'):
                    key = k.split(':', 1)[-1].strip().lower()
                    comment_map[key] = v
        except Exception:
            continue
    return comment_map

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.type_map = load_type_json(os.path.join(CFG_PATH, 'cfg.json'))
        self.comment_map = load_comment_jsons(CFG_PATH)
        self.sections, self.section_items, self.section_lines, self.ini_lines = parse_ini_with_comments(INI_PATH)
        self.section_file_map = self.build_section_file_map()
        self.tree_model = QStandardItemModel()
        self.ui.treeView.setModel(self.tree_model)
        self.ui.treeView.setHeaderHidden(True)
        self.build_tree()
        self.ui.treeView.selectionModel().selectionChanged.connect(self.on_tree_selected)
        self.ui.searchButton.clicked.connect(self.on_search)
        self.ui.saveButton.clicked.connect(self.on_save)
        self.current_section = None

    def build_section_file_map(self):
        # 记录每个section的来源文件
        file_map = {}
        loaded_files = []
        def _parse(filepath, loaded_files):
            filepath = os.path.abspath(filepath)
            if filepath in loaded_files or not os.path.isfile(filepath):
                return {}
            loaded_files.append(filepath)
            sections = {}
            includes = []
            with open(filepath, encoding='utf-8') as f:
                lines = f.readlines()
            current_section = None
            in_include_block = False
            for line in lines:
                lstr = line.strip()
                if lstr.startswith('[#include]') or lstr.startswith(';[$Include]'):
                    in_include_block = True
                    continue
                if in_include_block:
                    if lstr.startswith('[') and lstr.endswith(']'):
                        in_include_block = False
                    elif lstr.startswith(';') or not lstr or '=' not in lstr:
                        continue
                    else:
                        num, inc_file = lstr.split('=', 1)
                        inc_file = inc_file.strip()
                        if inc_file and inc_file.lower().endswith('.ini'):
                            inc_path = os.path.join(os.path.dirname(filepath), inc_file)
                            if os.path.isfile(inc_path):
                                includes.append(inc_path)
                        continue
                if lstr.startswith('[') and lstr.endswith(']'):
                    current_section = lstr[1:-1].strip()
                    sections[current_section] = filepath
            for inc_path in includes:
                inc_sections = _parse(inc_path, loaded_files)
                for sec, f in inc_sections.items():
                    if sec.endswith('Types'):
                        if sec in sections:
                            continue
                    sections[sec] = f
            return sections
        return _parse(INI_PATH, loaded_files)

    def build_tree(self, search_keyword=None):
        self.tree_model.clear()
        classified_sections = set()
        for type_name, type_section in self.type_map.items():
            type_item = QStandardItem(type_name)
            if type_section:
                if type_section in self.sections:
                    for key in self.sections[type_section]:
                        sec_name = self.section_items[type_section][key]
                        if sec_name in self.sections:
                            if search_keyword and search_keyword not in sec_name:
                                continue
                            sec_item = QStandardItem(sec_name)
                            # 展示注释
                            comment = self.get_section_comment(sec_name)
                            if comment:
                                sec_item.setToolTip(comment)
                            type_item.appendRow(sec_item)
                            classified_sections.add(sec_name)
                    if search_keyword and search_keyword not in type_section:
                        pass
                    else:
                        sec_item = QStandardItem(type_section)
                        comment = self.get_section_comment(type_section)
                        if comment:
                            sec_item.setToolTip(comment)
                        type_item.appendRow(sec_item)
                        classified_sections.add(type_section)
            self.tree_model.appendRow(type_item)
        other_item = QStandardItem("其他")
        for sec in self.sections:
            if sec not in classified_sections and sec != '':
                if search_keyword and search_keyword not in sec:
                    continue
                sec_item = QStandardItem(sec)
                comment = self.get_section_comment(sec)
                if comment:
                    sec_item.setToolTip(comment)
                other_item.appendRow(sec_item)
        self.tree_model.appendRow(other_item)

    def get_section_comment(self, section):
        # Section有UIName则查找注释
        items = self.section_items.get(section, {})
        ui_name = items.get('UIName', '').lower()
        if ui_name and ui_name in self.comment_map:
            return self.comment_map[ui_name]
        return None

    def on_tree_selected(self, selected, deselected):
        indexes = selected.indexes()
        if not indexes or indexes[0].parent().isValid() is False:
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
        items = {}
        for row in range(self.ui.tableWidget.rowCount()):
            key_item = self.ui.tableWidget.item(row, 0)
            val_item = self.ui.tableWidget.item(row, 1)
            if key_item and val_item:
                items[key_item.text()] = val_item.text()
        self.section_items[self.current_section] = items
        # 只修改实际来源文件
        src_file = self.section_file_map.get(self.current_section, INI_PATH)
        sec_lines = None
        with open(src_file, encoding='utf-8') as f:
            lines = f.readlines()
        # 找到section
        current_section = None
        for idx, line in enumerate(lines):
            lstr = line.strip()
            if lstr.startswith('[') and lstr.endswith(']'):
                current_section = lstr[1:-1].strip()
            elif current_section == self.current_section:
                if '=' in lstr and not lstr.startswith(';'):
                    key = lstr.split('=', 1)[0].strip()
                    if key in items:
                        new_line = f"{key}={items[key]}\n"
                        lines[idx] = new_line
        with open(src_file, 'w', encoding='utf-8') as f:
            f.writelines(lines)