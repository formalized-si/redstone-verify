module mux2(input a, input b, input s, output y);
  assign y = s ? b : a;
endmodule
