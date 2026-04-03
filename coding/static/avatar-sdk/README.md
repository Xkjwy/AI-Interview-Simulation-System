# 讯飞虚拟人SDK集成说明

## 概述
本项目已成功集成讯飞虚拟人Web SDK，支持在AI助手侧边栏中使用虚拟人功能，**特别支持全双工语音交互模式**。

## 配置步骤

### 1. 获取API配置信息
请前往 [讯飞开放平台](https://www.xfyun.cn/) 注册账号并创建应用，获取以下配置信息：
- `appId`: 应用ID
- `apiKey`: API密钥
- `apiSecret`: API密钥
- `sceneId`: 场景ID

### 2. 配置SDK
在 `ai_assistant_sidebar.html` 文件中找到 `avatarConfig` 对象，填入您的配置信息：

```javascript
const avatarConfig = {
    serverUrl: 'wss://avatar.cn-huadong-1.xf-yun.com/v1/interact',
    appId: 'YOUR_APP_ID',           // 替换为您的appId
    apiKey: 'YOUR_API_KEY',         // 替换为您的apiKey  
    apiSecret: 'YOUR_API_SECRET',   // 替换为您的apiSecret
    sceneId: 'YOUR_SCENE_ID',       // 替换为您的sceneId（用于SDK初始化）
    avatar_id: 'YOUR_AVATAR_ID',    // 替换为您的虚拟人形象ID（用于启动虚拟人）
    // SDK初始化参数
    useInlinePlayer: true,          // 使用内联播放器
    binaryData: false               // 是否使用二进制数据
};
```

**注意：** 请将上述配置中的占位符替换为您从讯飞开放平台获取的真实值。

#### 参数说明

- **sceneId**: 场景ID，用于SDK初始化时设置全局参数，标识当前使用的场景配置
- **avatar_id**: 虚拟人形象ID，用于启动虚拟人时指定具体的虚拟人形象，不同的avatar_id对应不同的虚拟人外观和特征
- 这两个参数是独立的，sceneId用于场景配置，avatar_id用于形象选择

### 3. 全双工配置说明
系统已预配置全双工模式，支持以下功能：
- **语音识别(ASR)**: 实时语音转文字
- **语音合成(TTS)**: 文字转语音播放
- **VAD检测**: 自动检测语音开始和结束
- **打断功能**: 支持用户打断虚拟人播放
- **自动录音**: 自动开始和停止录音

## 使用方法

### 基础使用
1. 打开AI助手侧边栏（点击右下角的"小智"按钮）
2. 切换到"虚拟人"模式
3. SDK会自动初始化并启动虚拟人
4. 点击"语音对话"按钮开始全双工语音交互

### 全双工模式特性
- **连续对话**: 无需重复点击按钮，支持连续语音交互
- **实时反馈**: 实时显示语音识别结果和虚拟人回复
- **智能打断**: 用户说话时自动打断虚拟人播放
- **状态指示**: 清晰显示录音、处理、播放等状态

## 功能特性

### 核心功能
- ✅ **全双工语音交互** - 支持连续对话，无需重复操作
- ✅ **实时语音识别** - 边说边识别，实时显示结果
- ✅ **智能语音合成** - 高质量TTS，支持多种音色
- ✅ **VAD语音检测** - 自动检测语音开始和结束
- ✅ **打断功能** - 用户说话时自动打断虚拟人
- ✅ **自动录音控制** - 智能录音开始和停止

### 界面功能
- ✅ 虚拟人视频播放
- ✅ 实时字幕显示
- ✅ 状态指示器（录音中、处理中、播放中等）
- ✅ 错误处理和用户提示
- ✅ 响应式UI设计

### 技术特性
- ✅ 自动SDK初始化
- ✅ 事件驱动架构
- ✅ 完善的错误处理
- ✅ 资源自动清理
- ✅ 调试接口支持

## 全双工配置参数

### 语音识别(ASR)配置
```javascript
asr: {
    language: 'zh_cn',          // 语言设置
    domain: 'iat',              // 识别领域
    accent: 'mandarin',         // 方言
    sample_rate: 16000,         // 采样率
    vad_eos: 3000,              // 静音检测超时时间
    result_type: 'complete'     // 结果类型
}
```

### 语音合成(TTS)配置
```javascript
tts: {
    vcn: 'xiaoyan',             // 发音人
    speed: 50,                  // 语速 (0-100)
    volume: 50,                 // 音量 (0-100)
    pitch: 50,                  // 音调 (0-100)
    engine_type: 'intp65',      // 合成引擎
    text_type: 'text',          // 文本类型
    sample_rate: 16000,         // 采样率
    channels: 1,                // 声道数
    bit_depth: 16,              // 位深度
    frame_size: 1280,           // 音频帧大小
    rdn: '2',                   // 数字读法
    audio_format: '16k',        // 音频格式 (16k采样率)
    tte: '1',                   // 文本编码
    auf: 'audio/L16;rate=16000', // 音频格式
    aue: 'raw'                  // 音频编码
}
```

### 全双工模式配置
```javascript
duplex: {
    enable: true,               // 启用全双工
    vad_enable: true,           // 启用VAD
    interrupt_enable: true,     // 启用打断功能
    auto_start_record: true,    // 自动开始录音
    max_record_time: 60000      // 最大录音时间
}
```

## API接口

### 核心方法
- `initAvatarSDK()`: 初始化SDK
- `startAvatar()`: 启动虚拟人
- `stopAvatar()`: 停止虚拟人
- `sendTextToAvatar(text)`: 发送文本到虚拟人
- `destroyAvatarInstance()`: 销毁虚拟人实例

### 播放器方法
- `getPlayerInstance()`: 获取播放器实例
- `createPlayerInstance(wrapper)`: 创建播放器实例
- `listenPlayerEvents(player)`: 监听播放器事件

### 全双工方法
- `startDuplexRecording()`: 开始全双工录音
- `stopDuplexRecording()`: 停止全双工录音
- `interruptAvatar()`: 打断虚拟人播放
- `handleUserVoiceInput(text)`: 处理用户语音输入

### 工具方法
- `checkAvatarConfig()`: 检查配置完整性
- `updateAvatarStatus(status)`: 更新状态显示
- `updateSubtitle(text)`: 更新字幕显示
- `updateVoiceButtonForDuplex()`: 更新语音按钮功能

## 事件监听

### 连接事件
- `connected`: 连接成功
- `disconnected`: 连接断开
- `error`: 错误事件

### 全双工事件
- `record_start`: 录音开始
- `record_stop`: 录音结束
- `asr_result`: 语音识别结果
- `tts_start`: 语音合成开始
- `tts_end`: 语音合成结束
- `interrupt`: 打断事件
- `vad_start`: VAD检测开始
- `vad_end`: VAD检测结束

## API文档
详细的API文档请参考：https://www.yuque.com/xnrpt/bbc1du/ht4a2a2vstvb13se

## 调试方法
在浏览器控制台中可以使用以下全局变量进行调试：

### 基础调试
- `window.avatarInstance`: 虚拟人实例
- `window.startAvatar()`: 启动虚拟人
- `window.stopAvatar()`: 停止虚拟人
- `window.initAvatarSDK()`: 初始化SDK

### 全双工调试
- `window.startDuplexRecording()`: 开始全双工录音
- `window.stopDuplexRecording()`: 停止全双工录音
- `window.interruptAvatar()`: 打断虚拟人
- `window.sendTextToAvatar(text)`: 发送文本
- `window.checkAvatarConfig()`: 检查配置

### 调试示例
```javascript
// 检查配置
window.checkAvatarConfig();

// 发送测试文本
window.sendTextToAvatar('你好，我是虚拟人助手');

// 开始录音测试
window.startDuplexRecording();

// 停止录音测试
window.stopDuplexRecording();
```

## 注意事项

### 配置要求
1. **必填配置**: 必须填入正确的讯飞开放平台配置信息
2. **场景配置**: sceneId必须是支持全双工的场景
3. **权限配置**: 确保应用有语音识别和合成权限

### 环境要求
1. **HTTPS环境**: 必须在HTTPS环境下才能使用麦克风
2. **浏览器权限**: 首次使用需要用户授权麦克风权限
3. **网络环境**: 需要稳定的网络连接

### 浏览器兼容
1. **推荐浏览器**: Chrome、Edge、Firefox最新版本
2. **不支持**: IE浏览器
3. **移动端**: 支持移动端浏览器，但体验可能有差异

### 性能优化
1. **资源管理**: 页面卸载时自动清理SDK资源
2. **错误恢复**: 自动重连和错误恢复机制
3. **状态管理**: 完善的状态管理和用户反馈

## 故障排除

### 常见问题
1. **配置不完整**: 检查avatarConfig中的所有字段是否正确填写
2. **连接失败**: 检查网络连接和配置信息
3. **录音失败**: 检查麦克风权限和HTTPS环境
4. **播放失败**: 检查音频权限和设备状态

### 错误代码
- 配置错误: 检查控制台中的配置验证信息
- 网络错误: 检查网络连接和服务器状态
- 权限错误: 检查浏览器权限设置