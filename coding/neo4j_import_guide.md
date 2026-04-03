# Neo4j Dump文件导入指南

## 前提条件
1. 确保已安装Neo4j数据库
2. 确保Neo4j服务已停止
3. 确保有足够的磁盘空间

## 导入步骤

### 方法一：使用neo4j-admin load命令（推荐）

1. **停止Neo4j服务**
   ```bash
   # Windows
   neo4j stop
   
   # 或者在服务管理器中停止Neo4j服务
   ```

2. **备份现有数据库（可选但推荐）**
   ```bash
   # 备份现有的数据库目录
   copy "C:\Neo4j\data\databases\neo4j" "C:\Neo4j\data\databases\neo4j_backup"
   ```

3. **执行导入命令**
   ```bash
   # 基本语法
   neo4j-admin database load --from-path="dump文件路径" [数据库名称]
   
   # 具体命令（根据你的Neo4j版本调整）
   # Neo4j 4.x及以上版本
   neo4j-admin database load --from-path="e:\25数媒大赛\coding" neo4j --overwrite-destination
   
   # Neo4j 3.x版本
   neo4j-admin load --from="e:\25数媒大赛\coding\test.dump" --database=neo4j --force
   ```

4. **启动Neo4j服务**
   ```bash
   neo4j start
   ```

### 方法二：直接替换数据库文件

1. **停止Neo4j服务**
2. **找到Neo4j数据目录**
   - 默认路径：`C:\Neo4j\data\databases\neo4j`
   - 或查看neo4j.conf中的`dbms.directories.data`配置

3. **备份并替换**
   ```bash
   # 备份现有数据
   move "C:\Neo4j\data\databases\neo4j" "C:\Neo4j\data\databases\neo4j_backup"
   
   # 创建新目录并复制dump文件
   mkdir "C:\Neo4j\data\databases\neo4j"
   copy "e:\25数媒大赛\coding\test.dump" "C:\Neo4j\data\databases\neo4j\"
   ```

4. **启动Neo4j服务**

## 常见问题解决

### 1. 权限问题
确保运行命令的用户有足够权限访问Neo4j目录和dump文件

### 2. 版本兼容性
确保dump文件的Neo4j版本与当前安装的版本兼容

### 3. 内存不足
如果数据量大，可能需要调整Neo4j的内存配置：
```
# 在neo4j.conf中调整
dbms.memory.heap.initial_size=1G
dbms.memory.heap.max_size=2G
```

### 4. 文件路径问题
Windows系统中注意使用正确的路径分隔符，建议使用双引号包围路径

## 验证导入结果

1. **启动Neo4j Browser**
   - 访问：http://localhost:7474
   - 默认用户名/密码：neo4j/neo4j

2. **执行查询验证**
   ```cypher
   // 查看节点总数
   MATCH (n) RETURN count(n)
   
   // 查看关系总数
   MATCH ()-[r]->() RETURN count(r)
   
   // 查看数据库schema
   CALL db.schema.visualization()
   ```

## 注意事项

1. 导入前务必备份现有数据
2. 确保Neo4j服务完全停止后再进行导入操作
3. 大型dump文件导入可能需要较长时间
4. 导入完成后检查日志文件确认无错误