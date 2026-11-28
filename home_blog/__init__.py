import pymysql

# 使用 pymysql 作为 MySQL 驱动，兼容未安装 mysqlclient(C 库) 的环境
pymysql.install_as_MySQLdb()
