cmake_minimum_required(VERSION 3.20)
project(AutoTEC VERSION 5.1.1 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)
find_package(Qt6 REQUIRED COMPONENTS Widgets)
qt_add_executable(AutoTEC-Cpp main.cpp componentes.h)
# Fonte de ícones (Material Icons) e ícone da janela, iguais aos da versão Python
qt_add_resources(AutoTEC-Cpp "recursos"
  PREFIX "/"
  BASE "${CMAKE_CURRENT_SOURCE_DIR}/../../recursos"
  FILES
    "${CMAKE_CURRENT_SOURCE_DIR}/../../recursos/fontes/AutoTEC-Icons.ttf"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../recursos/app_icon.png")
target_link_libraries(AutoTEC-Cpp PRIVATE Qt6::Widgets)
if(MSVC)
  target_compile_options(AutoTEC-Cpp PRIVATE /utf-8)
endif()
if(WIN32)
  target_link_libraries(AutoTEC-Cpp PRIVATE shell32 advapi32)
endif()
