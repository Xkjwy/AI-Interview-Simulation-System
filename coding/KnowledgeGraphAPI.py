from neo4j import GraphDatabase
import json
class KnowledgeGraphAPI:
    def __init__(self, uri, user, password, database):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.database = database

    def get_graph_data(self, limit=50000):
        """获取知识图谱数据用于前端显示"""
        with self.driver.session(database=self.database) as session:
            # 获取节点
            nodes_query = f"MATCH (n:Entity) RETURN n.name as name LIMIT {limit}"
            nodes_result = session.run(nodes_query)
            nodes = [{"id": record["name"], "label": record["name"]} for record in nodes_result]

            # 获取边
            edges_query = f"""
            MATCH (s:Entity)-[r:RELATION]->(o:Entity) 
            RETURN s.name as source, o.name as target, r.type as relationship
            LIMIT {limit}
            """
            edges_result = session.run(edges_query)
            edges = [
                {
                    "source": record["source"],
                    "target": record["target"],
                    "label": record["relationship"]
                } for record in edges_result
            ]

            return {"nodes": nodes, "edges": edges}

    def get_node_training_questions(self, node_name):
        """根据节点获取相关训练问题"""
        with self.driver.session(database=self.database) as session:
            query = """
            MATCH (n:Entity {name: $node_name})-[r:RELATION]-(related:Entity)
            RETURN n.name as entity, r.type as relation, related.name as related_entity
            LIMIT 10
            """
            result = session.run(query, node_name=node_name)
            relationships = result.data()

            # 基于关系生成训练问题
            questions = []
            for rel in relationships:
                question = f"请解释{rel['entity']}与{rel['related_entity']}之间的{rel['relation']}关系"
                questions.append({
                    "question": question,
                    "entity": rel['entity'],
                    "relation": rel['relation'],
                    "related_entity": rel['related_entity']
                })

            return questions

