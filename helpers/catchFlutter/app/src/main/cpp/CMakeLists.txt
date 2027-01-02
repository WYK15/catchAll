cmake_minimum_required(VERSION 3.22.1)
project(catchflutter LANGUAGES CXX)

add_library(catchflutter SHARED
    catchflutter.cpp
)

target_link_options(catchflutter PRIVATE "-Wl,-z,max-page-size=16384")

find_library(log-lib log)

target_link_libraries(catchflutter
    ${log-lib}
)
