# LensFlow Unified Design System

**目标:** 让 B 端工作区继承品牌主页的视觉 DNA，建立统一的设计语言

---

## 品牌主页视觉 DNA 提取

### 1. 圆角系统 (Border Radius)

**品牌主页使用:**
```css
border-radius: 16px;  /* 主卡片 (material-stat-card, analysis-photo) */
border-radius: 18px;  /* 特殊卡片 (analysis-summary-body) */
border-radius: 20px;  /* 登录面板 (login-panel) */
border-radius: 50%;   /* 圆形 (主题切换, eyeline点) */
border-radius: 999px; /* 胶囊按钮 (booking-list button, primary-button) */
```

**现有 Token (index.css):**
```css
--radius-sm: 6px;
--radius-md: 10px;
--radius-lg: 12px;
--radius-card: 12px;
--radius-button: 8px;
--radius-pill: 999px;
```

**问题:** Token 定义较小，但 material.css 直接写 16px/18px/20px  
**解决方案:** 统一使用 Token，更新 Token 值以匹配品牌主页

### 2. 配色系统 (Color Palette)

**深色主题 (默认):**
- 页面背景: `--mat-page: #101217`
- 面板背景: `--mat-panel: #171a21`
- 控件背景: `--mat-control: #20252f`
- 主文字: `--mat-text: #f0f1f3`
- 次要文字: `--mat-muted: #a0a8b7`
- 边框: `--mat-border: #343c49`
- 分隔线: `--mat-line: #2b303a`
- 强调色: `--mat-accent: #b5c8e7` (低饱和蓝)
- 焦点: `--mat-focus: #a8c7f5`

**浅色主题:**
- 页面背景: `--mat-page: #f5f4f0` (暖灰米色)
- 面板背景: `--mat-panel: #fffefa`
- 控件背景: `--mat-control: #efeee9`
- 主文字: `--mat-text: #202b3b`
- 次要文字: `--mat-muted: #596577`
- 边框: `--mat-border: #c5ccd4`
- 强调色: `--mat-accent: #435f88`

**特点:**
- 低饱和度蓝灰色系
- 深色主题为主（摄影工作流）
- 浅色主题暖灰基调
- 避免纯白/纯黑

### 3. 排版系统 (Typography)

**字体族:**
```css
--font-sans: ...  /* 正文 */
--font-mono: ...  /* Overline, Eyeline, Code */
--font-numeric: ... /* 数字 */
```

**字号层级:**
```css
/* 超大标题 */
h1: 44px-60px, font-weight: 500, letter-spacing: -1.8px ~ -2px

/* 大标题 */
h2: 34px-38px, font-weight: 500, letter-spacing: -1.3px

/* 小标题 */
h2: 18px-21px, font-weight: 500, letter-spacing: -0.2px ~ -0.5px

/* 数字统计 */
strong: 58px-36px, font-weight: 350-300, letter-spacing: -2px
font-variant-numeric: tabular-nums

/* Overline/Eyeline */
9px-11px, font-family: mono, letter-spacing: 1.2px-1.5px

/* 正文 */
12px-13px, line-height: 1.8-1.9
```

**特点:**
- 大标题极简鲜明，负字间距
- 等宽字体用于标签和代码
- 数字使用 tabular-nums
- Overline 小号大间距

### 4. 间距系统 (Spacing)

**卡片内边距:**
```css
padding: 24px;      /* 标准卡片 */
padding: 28px;      /* 分析卡片 */
padding: 40px;      /* 登录面板 */
```

**卡片间距:**
```css
gap: 20px;          /* stat-grid */
gap: 22px;          /* analysis-grid */
gap: 100px;         /* login-body 左右 */
```

**元素间距:**
```css
gap: 10px;          /* 小元素 */
gap: 20px-24px;     /* 中等元素 */
margin: 0 0 22px;   /* eyeline 底部 */
```

### 5. 边框和材质 (Border & Surface)

**边框:**
```css
border: 1px solid var(--mat-border);   /* 标准边框 */
border-bottom: 1px solid var(--mat-line);  /* 分隔线 */
```

**阴影:**
```css
--shadow-card: none;   /* 深色模式无阴影 */
box-shadow: none;      /* 品牌主页不使用阴影 */
```

**特殊效果:**
```css
backdrop-filter: blur(18px);  /* 导航栏毛玻璃 */
```

**特点:**
- 细边框为主（1px）
- 深色模式不用阴影
- 通过边框颜色变化展示层次
- 特殊区域使用毛玻璃

### 6. 交互状态 (Interaction States)

**Hover:**
```css
background: var(--mat-hover);           /* #1d222c 深色 / #efeee9 浅色 */
border-color: var(--mat-hover-border);  /* #62748f 深色 / #6b7d99 浅色 */
transition: border-color .15s;
```

**Focus:**
```css
outline: 2px solid var(--mat-focus);  /* #a8c7f5 深色 / #365d98 浅色 */
outline-offset: 4px;
```

**Active/Pressed:**
```css
background: var(--mat-nav-active);  /* 导航激活 */
color: var(--mat-nav-text);
border: 1px solid var(--mat-nav-border);
```

**特点:**
- 柔和的背景色变化
- 边框颜色响应
- 明显的 Focus ring
- 动效克制（0.15s）

### 7. 鼠标光晕 (Cursor Glow)

**实现:**
```typescript
// useCardCursorGlow.ts
includePortals: true
```

```css
/* card-cursor-glow.css */
[data-cursor-card]::after {
  content: '';
  position: absolute;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: radial-gradient(circle, ...);
  opacity: 0;
  transform: translate(-50%, -50%);
  pointer-events: none;
  transition: opacity 0.2s;
}
```

**特点:**
- 球形光晕跟随鼠标
- 半径约 20px，模糊 6px
- 深色主题蓝色，浅色主题中蓝色
- 不超出卡片边界

### 8. 按钮系统 (Buttons)

**主按钮 (Primary):**
```css
border: 1px solid var(--mat-button-border);
border-radius: 999px;  /* 胶囊 */
background: var(--mat-control);
color: var(--mat-button-text);
min-height: 52px;
font-size: 12px-13px;
```

**次要按钮 (Secondary):**
```css
border: 1px solid transparent;
background: transparent;
color: var(--mat-text);
```

**特点:**
- 胶囊形状 (999px)
- 细边框
- Hover 背景色变化
- 不使用强烈阴影

### 9. 图形元素 (Graphics)

**Eyeline 前缀:**
```css
.material-eyeline:before {
  content: '';
  width: 5px;
  height: 5px;
  background: var(--mat-accent);
  border-radius: 50%;
}
```

**Overline 标签:**
```css
font-family: var(--font-mono);
font-size: 9px-11px;
letter-spacing: 1.2px-1.5px;
color: var(--mat-muted);
```

**特点:**
- 小圆点 + Mono 字体
- 极简符号语言
- 低对比度标签

### 10. 摄影元素 (Photography Elements)

**品牌主页:**
- 粒子人物 (ParticlePortrait)
- 光学图形 (material-light-study)

**工作区应包含:**
- 真实照片封面
- 照片网格展示
- 图片编辑画布
- 缩略图列表

**特点:**
- 摄影是核心内容，不能隐藏
- 照片应有适当圆角
- 使用真实授权缩略图
- 加载状态清晰

---

## 工作区设计规范

### 1. 页面布局

**顶部导航:**
- 最大宽度: 1264px (1360px @ 1500px+)
- 高度: 88px (74px @ mobile)
- 毛玻璃背景
- Logo + 导航项 + 工具

**主内容区:**
- 最大宽度: 1264px (1360px @ 1500px+)
- 左右内边距: 32px (16px @ mobile)
- 背景: var(--mat-page)

**卡片容器:**
- 边框: 1px solid var(--mat-border)
- 圆角: 16px (统一)
- 背景: var(--mat-panel)
- 内边距: 24px

### 2. 控件规范

**Select / Dropdown:**
- 自定义面板，非浏览器默认
- 圆角: var(--radius-card)
- 边框: 1px solid var(--mat-border)
- Hover 高亮: var(--mat-hover)
- 键盘操作: ↑↓选择, Enter确认, Esc关闭

**Checkbox / Radio:**
- 自定义外观
- 尺寸: 18px x 18px
- 边框: 2px solid var(--mat-border)
- 选中: 填充 var(--mat-accent)
- Focus ring: 2px offset 4px

**Input / Textarea:**
- 背景: var(--mat-control)
- 边框: 1px solid var(--mat-border)
- 圆角: var(--radius-md)
- Focus: border-color var(--mat-focus)
- 占位符: var(--mat-placeholder)

**Button:**
- 主按钮: 胶囊 (999px)
- 次要按钮: 透明背景
- 最小高度: 40px-52px
- 字号: 12px-13px

### 3. 响应式断点

```css
@media(min-width: 1500px) { max-width: 1360px; }
@media(max-width: 1000px) { /* 调整间距 */ }
@media(max-width: 720px)  { /* 堆叠布局 */ }
@media(max-width: 480px)  { /* 移动优化 */ }
```

### 4. 可访问性

- Focus ring 清晰可见
- 键盘操作完整
- ARIA 标签正确
- 色彩对比度符合 WCAG AA
- 支持屏幕阅读器

---

## 禁止事项

❌ **不允许使用浏览器默认控件:**
- 不使用原生 `<select>` 灰色下拉框
- 不使用原生 `<input type="checkbox">` 
- 不使用原生 `<input type="radio">`
- 所有控件必须自定义外观

❌ **不允许破坏品牌视觉:**
- 不使用纯白 (#fff) 或纯黑 (#000) 背景
- 不使用强烈阴影 (box-shadow: 0 4px 20px ...)
- 不使用高饱和度颜色
- 不使用随意圆角 (8px, 13px, 24px)

❌ **不允许忽略现有基础:**
- 不重写已有的 ThumbnailPool
- 不删除现有的权限检查
- 不破坏现有的业务状态机
- 不覆盖主页粒子系统

---

## 下一步实施

### Phase 2: 实现高品质控件库
- Select
- DropdownMenu
- Checkbox
- Radio
- Switch
- Tabs

### Phase 3: Orders 页面改造
- 保留照片封面
- 主操作: "进入修图"
- 更多操作菜单

### Phase 4: 统一影像工作台
- 照片列表 + 画布 + 分析面板
- 整合修图和分析

### Phase 5: 其他页面统一
- Company Status
- Dashboard

### Phase 6: 浏览器验收
- 实际验证
- 截图对比
- 修复问题

---

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>
